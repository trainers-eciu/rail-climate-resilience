"""Alert rules applied to the hourly forecast of one point (pure logic, no I/O)"""

from dataclasses import dataclass
from operator import attrgetter

import config
import pandas as pd

ALERT_COLUMNS = [
    "date",
    "hazard",
    "level",
    "value",
    "threshold",
    "rule",
    "verified",
    "lead_time_h",
]


@dataclass
class ThresholdRule:
    """One alert level of a hazard: fires when the value reaches `threshold`"""

    level: int
    threshold: float
    rule: str
    verified: bool = True


def hours_after(time: pd.Timestamp, forecast_run: pd.Timestamp) -> float:
    """Hours from the forecast run to `time`, never negative"""
    return max(0.0, (time - forecast_run).total_seconds() / 3600)


def alert_window_end(forecast_run: pd.Timestamp) -> pd.Timestamp:
    """First hour after the alert window, ALERT_WINDOW_H hours after the run's hour"""
    return forecast_run.floor("h") + pd.Timedelta(hours=config.ALERT_WINDOW_H)


def alert_window(hourly: pd.DataFrame, forecast_run: pd.Timestamp) -> pd.DataFrame:
    """Rows from the forecast run's hour up to ALERT_WINDOW_H hours later"""
    start = forecast_run.floor("h")
    end = alert_window_end(forecast_run)
    return hourly[(hourly["time"] >= start) & (hourly["time"] < end)]


def daily_threshold_alerts(
    hourly: pd.DataFrame,
    value_column: str,
    hazard: str,
    rules: list[ThresholdRule],
    forecast_run: pd.Timestamp,
) -> list[dict]:
    """
    One alert per day where the daily max of `value_column` reaches a rule threshold.

    Only the highest level reached that day is kept. The value is the daily max, the lead
    time counts to the first hour that reaches the threshold of that level.
    """
    rules_high_first = sorted(rules, key=attrgetter("level"), reverse=True)
    alerts = []
    for date, day in hourly.groupby(hourly["time"].dt.date):
        day_max = float(day[value_column].max())
        for rule in rules_high_first:
            if day_max >= rule.threshold:
                first_hour = day.loc[day[value_column] >= rule.threshold, "time"].iloc[
                    0
                ]
                alerts.append(
                    {
                        "date": date,
                        "hazard": hazard,
                        "level": rule.level,
                        "value": round(day_max, 1),
                        "threshold": rule.threshold,
                        "rule": rule.rule,
                        "verified": rule.verified,
                        "lead_time_h": round(hours_after(first_hour, forecast_run), 1),
                    }
                )
                break
    return alerts


def heat_alerts(hourly: pd.DataFrame, forecast_run: pd.Timestamp) -> list[dict]:
    """
    Heat alerts from daily max air temperature over all fetched days.

    LHMT official criteria: a day with max air at or above HEAT_DAY_MIN_C is hazardous
    ("karštis"). When HEATWAVE_MIN_DAYS or more such days follow each other, every day of
    that run is severe ("kaitra"). Every fetched day counts towards a run, so a heatwave
    already under way, or one that goes on beyond 72 h, is still severe. Alert rows,
    like for the other hazards, only cover days whose first hot hour lies within the
    ALERT_WINDOW_H window.
    """
    days = hourly.groupby(hourly["time"].dt.date)["air_temp_c"].max()
    hot_dates = [
        date for date, day_max in days.items() if day_max >= config.HEAT_DAY_MIN_C
    ]

    runs: list[list] = []
    for date in hot_dates:
        if runs and (date - runs[-1][-1]).days == 1:
            runs[-1].append(date)
        else:
            runs.append([date])

    alerts = []
    for run in runs:
        is_heatwave = len(run) >= config.HEATWAVE_MIN_DAYS
        for date in run:
            if date < forecast_run.date():
                continue
            day = hourly[hourly["time"].dt.date == date]
            first_hour = day.loc[
                day["air_temp_c"] >= config.HEAT_DAY_MIN_C, "time"
            ].iloc[0]
            if first_hour >= alert_window_end(forecast_run):
                continue
            alerts.append(
                {
                    "date": date,
                    "hazard": "heat",
                    "level": config.LEVEL_SEVERE
                    if is_heatwave
                    else config.LEVEL_HAZARDOUS,
                    "value": round(float(days[date]), 1),
                    "threshold": config.HEAT_DAY_MIN_C,
                    "rule": "kaitra_3day" if is_heatwave else "karstis_30",
                    "verified": True,
                    "lead_time_h": round(hours_after(first_hour, forecast_run), 1),
                }
            )
    return alerts


def wind_rules(area: str) -> list[ThresholdRule]:
    """LHMT official wind gust criteria, the severe level depends on inland or coastal"""
    severe_ms = config.GUST_SEVERE_MS[area]
    return [
        ThresholdRule(
            config.LEVEL_HAZARDOUS, config.GUST_HAZARDOUS_MS, "smarkus_vejas_15"
        ),
        ThresholdRule(
            config.LEVEL_SEVERE, severe_ms, f"labai_smarkus_vejas_{severe_ms:.0f}"
        ),
    ]


RAIL_RULES = [
    ThresholdRule(
        config.LEVEL_SEVERE,
        config.RAIL_RESTRICTION_C,
        "rail_50c_team_assumption",
        verified=False,
    ),
]

RAIN_RULES = [
    ThresholdRule(
        config.LEVEL_HAZARDOUS, config.RAIN_HAZARDOUS_MM, "smarkus_lietus_15mm_12h"
    ),
    ThresholdRule(
        config.LEVEL_SEVERE, config.RAIN_SEVERE_MM, "labai_smarkus_lietus_50mm_12h"
    ),
]


def with_rain_window(hourly: pd.DataFrame) -> pd.DataFrame:
    """
    Copy of `hourly`, sorted by time, with rain_window_mm: rain over the past RAIN_WINDOW_H hours.

    The window is trailing (past hours only), so it never looks into later hours.
    """
    hourly = hourly.sort_values("time").copy()
    hourly["rain_window_mm"] = (
        hourly["precip_mm"].rolling(config.RAIN_WINDOW_H, min_periods=1).sum()
    )
    return hourly


def point_alerts(
    hourly: pd.DataFrame, forecast_run: pd.Timestamp, area: str
) -> pd.DataFrame:
    """
    All alerts for one forecast point, one row per day and hazard that triggers.

    `hourly` needs the columns time (timezone-aware, Europe/Vilnius), air_temp_c, gust_ms,
    precip_mm and rail_temp_c. Heat uses every fetched day, wind, rail and rain only the
    next ALERT_WINDOW_H hours.
    """
    hourly = with_rain_window(hourly)
    window = alert_window(hourly, forecast_run)

    alerts = heat_alerts(hourly, forecast_run)
    alerts += daily_threshold_alerts(
        window, "rail_temp_c", "rail", RAIL_RULES, forecast_run
    )
    alerts += daily_threshold_alerts(
        window, "gust_ms", "wind", wind_rules(area), forecast_run
    )
    alerts += daily_threshold_alerts(
        window, "rain_window_mm", "rain", RAIN_RULES, forecast_run
    )
    return pd.DataFrame(alerts, columns=ALERT_COLUMNS)


def alerts_per_segment(
    point_alert_table: pd.DataFrame,
    segment_map: pd.DataFrame,
    forecast_run: pd.Timestamp,
) -> pd.DataFrame:
    """
    Spread point alerts to every segment mapped to that point, in the shared alerts.csv layout.

    `point_alert_table` has a point_id column plus ALERT_COLUMNS. `segment_map` has
    segment_id and point_id. No row means no alert.
    """
    table = segment_map.merge(point_alert_table, on="point_id", how="inner")
    table["forecast_run"] = forecast_run.isoformat()
    columns = [
        "segment_id",
        "point_id",
        "date",
        "hazard",
        "level",
        "value",
        "threshold",
        "rule",
        "verified",
        "forecast_run",
        "lead_time_h",
    ]
    return (
        table[columns]
        .sort_values(["segment_id", "date", "hazard"])
        .reset_index(drop=True)
    )
