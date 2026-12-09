"""
Weather and alert engine: forecast, rail temperature estimate and alerts per segment.

Run from the repo root:
    uv run python weather/run.py                         live forecast -> weather/output/
    uv run python weather/run.py --demo                  SIMULATED heatwave -> weather/output/demo/
    uv run python weather/run.py --replay heatwave_2026  real past event -> weather/snapshots/
"""

import argparse
from pathlib import Path

import charts
import config
import demo
import geo
import pandas as pd
import rail_model
import replay
import rules
import sources

FORECAST_COLUMNS = [
    "point_id",
    "time",
    "air_temp_c",
    "wind_ms",
    "gust_ms",
    "precip_mm",
    "radiation_wm2",
    "rail_temp_c",
]


def build_points() -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """Forecast points (weather_points.csv layout), the segment-to-point map and the segment source"""
    segments, segment_source = sources.load_segments()
    points = geo.place_forecast_points(
        segments,
        config.HUB_STATIONS,
        config.POINT_SPACING_KM,
        config.COASTAL_WEST_OF_LON,
    )
    segment_map = geo.map_segments_to_points(segments, points)
    all_segment_ids = segments["segment_id"].tolist()
    ranges = []
    for point_id in points["point_id"]:
        mapped_ids = segment_map.loc[
            segment_map["point_id"] == point_id, "segment_id"
        ].tolist()
        ranges.append(geo.describe_segment_ranges(mapped_ids, all_segment_ids))
    points["segment_ids"] = ranges
    return points, segment_map, segment_source


def simulated_forecast(
    points: pd.DataFrame, forecast_run: pd.Timestamp
) -> pd.DataFrame:
    """SIMULATED heatwave for every point, in the same layout as the live forecast"""
    tables = []
    for point in points.itertuples():
        table = demo.simulated_hourly_weather(forecast_run, str(point.area))
        table.insert(0, "point_id", str(point.point_id))
        tables.append(table)
    return pd.concat(tables, ignore_index=True)


def with_rail_temp(
    forecast: pd.DataFrame,
    reflectance: float = config.RAIL_REFLECTANCE,
    h_eff_w_m2k: float = config.RAIL_H_EFF_W_M2K,
) -> pd.DataFrame:
    """Copy of `forecast` with the estimated rail temperature added"""
    forecast = forecast.copy()
    forecast["rail_temp_c"] = rail_model.estimate_rail_temp_c(
        forecast["air_temp_c"],
        forecast["radiation_wm2"],
        reflectance,
        h_eff_w_m2k,
    ).round(1)
    return forecast


def rail_sensitivity(
    archive: pd.DataFrame,
    points: pd.DataFrame,
    segment_map: pd.DataFrame,
    days: list,
) -> pd.DataFrame:
    """
    How the event's rail result changes with the rail model's two constants.

    For every case in RAIL_MODEL_CASES: the rise above air in full sun, the highest
    observed rail temperature on the line during the event, and the number of segment-days
    at or above the 50°C rule (team assumption), all on the most recent forecast.
    """
    rows = []
    for case, (reflectance, h_eff_w_m2k) in config.RAIL_MODEL_CASES.items():
        highest_c = float("-inf")
        point_tables = []
        for point in points.itertuples():
            latest = with_rail_temp(
                archive[
                    (archive["point_id"] == point.point_id) & (archive["lead_day"] == 0)
                ],
                reflectance,
                h_eff_w_m2k,
            )
            in_event = latest["time"].dt.date.isin(days)
            highest_c = max(highest_c, float(latest.loc[in_event, "rail_temp_c"].max()))
            table = replay.observed_alerts(latest, days, str(point.area))
            table = table[table["hazard"] == "rail"]
            table.insert(0, "point_id", str(point.point_id))
            point_tables.append(table)
        rail_rows = pd.concat(point_tables, ignore_index=True)
        segment_days = len(segment_map.merge(rail_rows, on="point_id"))
        rise_c = rail_model.estimate_rail_temp_c(
            0.0, config.FULL_SUN_WM2, reflectance, h_eff_w_m2k
        )
        rows.append(
            {
                "case": case,
                "reflectance": reflectance,
                "h_eff_w_m2k": h_eff_w_m2k,
                "rise_in_full_sun_c": round(rise_c, 1),
                "highest_rail_c": round(highest_c, 1),
                "rail_alert_segment_days": segment_days,
            }
        )
    return pd.DataFrame(rows)


def segment_alerts(
    forecast: pd.DataFrame,
    points: pd.DataFrame,
    segment_map: pd.DataFrame,
    forecast_run: pd.Timestamp,
) -> pd.DataFrame:
    """Alerts of every point, spread to its segments (alerts.csv layout)"""
    point_tables = []
    for point in points.itertuples():
        hourly = forecast[forecast["point_id"] == point.point_id]
        table = rules.point_alerts(hourly, forecast_run, str(point.area))
        table.insert(0, "point_id", str(point.point_id))
        point_tables.append(table)
    return rules.alerts_per_segment(
        pd.concat(point_tables, ignore_index=True), segment_map, forecast_run
    )


def write_outputs(
    output_dir: Path,
    points: pd.DataFrame,
    forecast: pd.DataFrame,
    alerts: pd.DataFrame,
    forecast_run: pd.Timestamp,
    example_name: str,
    simulated: bool,
    title_prefix: str = "",
) -> list[Path]:
    """Write the three shared files and the example charts, return the chart paths"""
    output_dir.mkdir(parents=True, exist_ok=True)
    points.to_csv(output_dir / "weather_points.csv", index=False)
    from_run_hour = forecast[forecast["time"] >= forecast_run.floor("h")]
    from_run_hour[FORECAST_COLUMNS].to_csv(output_dir / "forecast.csv", index=False)
    alerts.to_csv(output_dir / "alerts.csv", index=False)

    example = points[points["name"] == example_name].iloc[0]
    example_hourly = rules.with_rain_window(
        forecast[forecast["point_id"] == example["point_id"]]
    )
    example_window = rules.alert_window(example_hourly, forecast_run)
    return charts.save_example_charts(
        example_hourly, example, example_window, output_dir, simulated, title_prefix
    )


def print_alert_summary(alerts: pd.DataFrame) -> None:
    if len(alerts) > 0:
        summary = alerts.groupby(["hazard", "level"])["segment_id"].nunique()
        print("segments with alerts, by hazard and level:")
        print(summary.to_string())


def run_forecast(simulated: bool) -> None:
    """Live forecast, or the SIMULATED heatwave in demo mode"""
    output_dir = config.DEMO_OUTPUT_DIR if simulated else config.OUTPUT_DIR
    forecast_run = pd.Timestamp.now(tz=config.TIMEZONE).floor("s")
    if simulated:
        forecast_run = pd.Timestamp(config.DEMO_FORECAST_RUN).tz_convert(
            config.TIMEZONE
        )

    points, segment_map, segment_source = build_points()
    print(
        f"{len(points)} forecast points, {len(segment_map)} segments {segment_source}"
    )
    if simulated:
        print("DEMO MODE: weather is SIMULATED, not a forecast")
        forecast = simulated_forecast(points, forecast_run)
    else:
        forecast = sources.fetch_forecast(points)
    forecast = with_rail_temp(forecast)
    alerts = segment_alerts(forecast, points, segment_map, forecast_run)

    chart_paths = write_outputs(
        output_dir,
        points,
        forecast,
        alerts,
        forecast_run,
        config.EXAMPLE_POINT_NAME,
        simulated,
    )
    if simulated:
        (output_dir / config.SIMULATED_WEATHER_MARKER_FILE).touch()
    print(
        f"forecast run {forecast_run.isoformat()}, {len(alerts)} alert rows "
        f"written to {output_dir}"
    )
    print_alert_summary(alerts)
    print("charts: " + ", ".join(path.name for path in chart_paths))


def observed_segment_alerts(
    hourly: pd.DataFrame,
    points: pd.DataFrame,
    segment_map: pd.DataFrame,
    days: list,
) -> pd.DataFrame:
    """
    Alerts an event reached, per segment, judged on `hourly` weather (any source).

    `hourly` holds point_id, time and the weather columns. The forecast_run column of the
    result is unused (set to the last event day).
    """
    point_tables = []
    for point in points.itertuples():
        point_hourly = with_rail_temp(hourly[hourly["point_id"] == point.point_id])
        table = replay.observed_alerts(point_hourly, days, str(point.area))
        table.insert(0, "point_id", str(point.point_id))
        point_tables.append(table)
    last_day = pd.Timestamp(days[-1]).tz_localize(config.TIMEZONE)
    return rules.alerts_per_segment(
        pd.concat(point_tables, ignore_index=True), segment_map, last_day
    )


def run_replay(event_name: str) -> None:
    """
    Replay a real past event from archived forecasts.

    Every morning from REPLAY_DAYS_BEFORE days before the event to its last day is
    rebuilt from the archive and run through the same rules. The results are compared
    with what the event reached (lead_times.csv), and the morning
    REPLAY_SNAPSHOT_DAYS_BEFORE_PEAK days before the peak is written as a snapshot in
    the shared layout.
    """
    event = config.REPLAY_EVENTS[event_name]
    days = replay.event_days(event.first_day, event.last_day)
    mornings = replay.issue_times(event.first_day, event.last_day)
    points, segment_map, segment_source = build_points()
    print(
        f"replay {event.title}: {len(mornings)} forecast mornings, "
        f"{len(points)} points, {len(segment_map)} segments {segment_source}"
    )

    # past days for counting a heatwave and the rain sum, future days up to the oldest lead
    first_date = (mornings[0] - pd.Timedelta(days=3)).date()
    last_date = pd.Timestamp(event.last_day).date() + pd.Timedelta(
        days=config.REPLAY_MAX_LEAD_DAYS
    )
    archive = sources.fetch_previous_runs(
        points, str(first_date), str(last_date), config.REPLAY_MAX_LEAD_DAYS
    )

    forecasts = {}
    alert_tables = []
    for morning in mornings:
        point_forecasts = []
        for point in points.itertuples():
            point_archive = archive[archive["point_id"] == point.point_id]
            hourly = replay.issued_forecast(point_archive, morning)
            hourly.insert(0, "point_id", str(point.point_id))
            point_forecasts.append(hourly)
        forecast = with_rail_temp(pd.concat(point_forecasts, ignore_index=True))
        forecasts[morning] = forecast
        alert_tables.append(segment_alerts(forecast, points, segment_map, morning))
    forecast_alerts = pd.concat(alert_tables, ignore_index=True)

    latest = archive[archive["lead_day"] == 0]
    observed = observed_segment_alerts(latest, points, segment_map, days)
    lead_times = replay.lead_time_table(forecast_alerts, observed, days, event.hazards)

    reanalysis = sources.fetch_reanalysis(points, str(first_date), str(last_date))
    observed_era5 = observed_segment_alerts(reanalysis, points, segment_map, days)
    lead_times_era5 = replay.lead_time_table(
        forecast_alerts, observed_era5, days, event.hazards
    )
    summary = pd.concat(
        [
            replay.outcome_summary(lead_times, "short-range forecast (ICON)"),
            replay.outcome_summary(lead_times_era5, "ERA5 reanalysis"),
        ],
        ignore_index=True,
    )

    peak = replay.peak_day(observed, days)
    snapshot_run = (
        pd.Timestamp(peak)
        - pd.Timedelta(days=config.REPLAY_SNAPSHOT_DAYS_BEFORE_PEAK)
        + pd.Timedelta(hours=config.REPLAY_ISSUE_HOUR)
    ).tz_localize(config.TIMEZONE)
    if snapshot_run not in forecasts:
        snapshot_run = mornings[0]
    snapshot_alerts = forecast_alerts[
        forecast_alerts["forecast_run"] == snapshot_run.isoformat()
    ]

    output_dir = config.SNAPSHOTS_DIR / f"replay_{event_name}"
    title_prefix = f"REPLAY, forecast of {snapshot_run.strftime('%d %b %Y %H:%M')}: "
    chart_paths = write_outputs(
        output_dir,
        points,
        forecasts[snapshot_run],
        snapshot_alerts,
        snapshot_run,
        event.example_point,
        False,
        title_prefix,
    )
    lead_times.to_csv(output_dir / "lead_times.csv", index=False)
    sensitivity = rail_sensitivity(archive, points, segment_map, days)
    sensitivity.to_csv(output_dir / "rail_sensitivity.csv", index=False)
    lead_times_era5.to_csv(output_dir / "lead_times_era5.csv", index=False)
    summary.to_csv(output_dir / "replay_summary.csv", index=False)
    lead_chart = output_dir / "chart_lead_times.png"
    charts.lead_time_chart(lead_times, event.title, lead_chart)

    print(f"peak day {peak}, snapshot = forecast of {snapshot_run.isoformat()}")
    print("outcomes (hits warned >= 24 h ahead as a share):")
    print(summary.to_string(index=False))
    print("rail model sensitivity (most recent forecast, estimate):")
    print(sensitivity.to_string(index=False))
    print(f"written to {output_dir}")
    print("charts: " + ", ".join(path.name for path in chart_paths + [lead_chart]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="use a SIMULATED heatwave")
    mode.add_argument(
        "--replay",
        choices=sorted(config.REPLAY_EVENTS),
        help="replay a real past event from archived forecasts",
    )
    arguments = parser.parse_args()
    if arguments.replay:
        run_replay(arguments.replay)
    else:
        run_forecast(arguments.demo)


if __name__ == "__main__":
    main()
