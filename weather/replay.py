"""Replay of a real past event from archived forecasts (pure logic, no I/O)"""

import math

import config
import pandas as pd
import rules

WEATHER_COLUMNS = ["air_temp_c", "wind_ms", "gust_ms", "precip_mm", "radiation_wm2"]

LEAD_TIME_COLUMNS = [
    "segment_id",
    "point_id",
    "hazard",
    "date",
    "outcome",
    "first_warning_run",
    "lead_time_h",
    "forecast_level",
    "observed_level",
    "observed_value",
]


def event_days(first_day: str, last_day: str) -> list:
    """Local dates of the event, first and last day included"""
    return list(pd.date_range(first_day, last_day, freq="D").date)


def issue_times(first_day: str, last_day: str) -> list[pd.Timestamp]:
    """
    Replayed forecast mornings: every day at REPLAY_ISSUE_HOUR, from REPLAY_DAYS_BEFORE
    days before the event to its last day.
    """
    start = pd.Timestamp(first_day) - pd.Timedelta(days=config.REPLAY_DAYS_BEFORE)
    mornings = pd.date_range(start, last_day, freq="D") + pd.Timedelta(
        hours=config.REPLAY_ISSUE_HOUR
    )
    return [morning.tz_localize(config.TIMEZONE) for morning in mornings]


def lead_day_needed(hours_ahead: float) -> int:
    """
    Archive lead day to use for an hour that lies `hours_ahead` after the forecast morning.

    Only forecasts issued at or before that morning may be used, so the lead day is
    rounded up: 5 h ahead uses the forecast from 24 h before (lead day 1), 30 h ahead the
    one from 48 h before (lead day 2). Hours at or before the morning use lead day 0, the
    most recent forecast, which stands in for the weather already known.
    """
    if hours_ahead <= 0:
        return 0
    return math.ceil(hours_ahead / 24)


def issued_forecast(archive: pd.DataFrame, issue_time: pd.Timestamp) -> pd.DataFrame:
    """
    The hourly forecast someone would have had at `issue_time`, rebuilt from the archive.

    `archive` holds one point's rows (time, lead_day and WEATHER_COLUMNS). For every hour
    the row with lead_day_needed is kept. Hours whose lead day is not in the archive are
    left out. Returns time plus WEATHER_COLUMNS, sorted by time.
    """
    hours_ahead = (archive["time"] - issue_time).dt.total_seconds() / 3600
    needed = [lead_day_needed(hours) for hours in hours_ahead]
    chosen = archive[archive["lead_day"] == pd.Series(needed, index=archive.index)]
    return chosen[["time"] + WEATHER_COLUMNS].sort_values("time").reset_index(drop=True)


def observed_alerts(latest: pd.DataFrame, days: list, area: str) -> pd.DataFrame:
    """
    Alerts the event actually reached, one point, judged on the most recent forecast.

    Each event day is checked on its own (rules run from midnight of that day, only rows
    for that day kept), so the result does not depend on a 72 h window. `latest` holds
    lead day 0 rows (time, WEATHER_COLUMNS and rail_temp_c). This is the short-range
    model, not station measurements.
    """
    tables = []
    for day in days:
        midnight = pd.Timestamp(day).tz_localize(config.TIMEZONE)
        day_alerts = rules.point_alerts(latest, midnight, area)
        tables.append(day_alerts[day_alerts["date"] == day])
    return pd.concat(tables, ignore_index=True)


def peak_day(observed: pd.DataFrame, days: list):
    """Event day with the most observed alert rows (the earliest one on a tie)"""
    counts = observed.groupby("date").size()
    best_day = days[0]
    for day in days:
        if counts.get(day, 0) > counts.get(best_day, 0):
            best_day = day
    return best_day


def lead_time_table(
    forecast_alerts: pd.DataFrame,
    observed: pd.DataFrame,
    days: list,
    hazards: list[str],
) -> pd.DataFrame:
    """
    First warning per segment, hazard and event day, compared with what was observed.

    `forecast_alerts` are segment alerts from all replayed mornings (alerts.csv layout),
    `observed` segment alerts from observed_alerts. Outcome is "hit" (forecast and
    observed), "false_alarm" (forecast only) or "missed" (observed only). For forecasts,
    first_warning_run is the earliest morning that flagged the day and lead_time_h its
    hours to the first hour over the threshold. forecast_level is the highest level any
    morning gave.
    """
    keys = ["segment_id", "point_id", "hazard", "date"]
    in_event = forecast_alerts["date"].isin(days) & forecast_alerts["hazard"].isin(
        hazards
    )
    forecasts = forecast_alerts[in_event].sort_values("forecast_run")
    first = forecasts.groupby(keys, as_index=False).first()
    highest = forecasts.groupby(keys, as_index=False)["level"].max()
    warned = first[keys + ["forecast_run", "lead_time_h"]].merge(highest, on=keys)
    warned = warned.rename(
        columns={"forecast_run": "first_warning_run", "level": "forecast_level"}
    )

    seen = observed[observed["date"].isin(days) & observed["hazard"].isin(hazards)]
    seen = seen[keys + ["level", "value"]].rename(
        columns={"level": "observed_level", "value": "observed_value"}
    )

    table = warned.merge(seen, on=keys, how="outer")
    has_forecast = table["forecast_level"].notna()
    has_observed = table["observed_level"].notna()
    table["outcome"] = "hit"
    table.loc[has_forecast & ~has_observed, "outcome"] = "false_alarm"
    table.loc[~has_forecast & has_observed, "outcome"] = "missed"
    table["forecast_level"] = table["forecast_level"].astype("Int64")
    table["observed_level"] = table["observed_level"].astype("Int64")
    return table[LEAD_TIME_COLUMNS].sort_values(keys).reset_index(drop=True)


SUMMARY_COLUMNS = [
    "observed_source",
    "hazard",
    "counted_as",
    "hits",
    "missed",
    "false_alarms",
    "hits_warned_24h_share",
    "median_lead_time_h",
]


def outcome_summary(lead_times: pd.DataFrame, observed_source: str) -> pd.DataFrame:
    """
    Hits, misses and false alarms per hazard, counted per segment-day and per point-day.

    Every segment takes its forecast point's alerts, so about 20 segment-days share one
    forecast. Point-days count each forecast once. The lead-time columns use the hits.
    """
    point_days = lead_times.drop_duplicates(["point_id", "hazard", "date", "outcome"])
    rows = []
    for counted_as, table in [("segment-days", lead_times), ("point-days", point_days)]:
        for hazard, rows_of_hazard in table.groupby("hazard"):
            hits = rows_of_hazard[rows_of_hazard["outcome"] == "hit"]
            early_share = None
            median_lead = None
            if len(hits) > 0:
                early_share = round(float((hits["lead_time_h"] >= 24).mean()), 2)
                median_lead = float(hits["lead_time_h"].median())
            rows.append(
                {
                    "observed_source": observed_source,
                    "hazard": hazard,
                    "counted_as": counted_as,
                    "hits": len(hits),
                    "missed": int((rows_of_hazard["outcome"] == "missed").sum()),
                    "false_alarms": int(
                        (rows_of_hazard["outcome"] == "false_alarm").sum()
                    ),
                    "hits_warned_24h_share": early_share,
                    "median_lead_time_h": median_lead,
                }
            )
    return pd.DataFrame(rows, columns=SUMMARY_COLUMNS)
