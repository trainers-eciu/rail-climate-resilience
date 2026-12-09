"""
Weather and alert engine: forecast, rail temperature estimate and alerts per segment.

Run from the repo root:
    uv run python weather/run.py          live Open-Meteo forecast -> weather/output/
    uv run python weather/run.py --demo   SIMULATED heatwave -> weather/output/demo/
"""

import argparse

import charts
import config
import demo
import geo
import pandas as pd
import rail_model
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--demo", action="store_true", help="use a SIMULATED heatwave")
    arguments = parser.parse_args()

    output_dir = config.DEMO_OUTPUT_DIR if arguments.demo else config.OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    forecast_run = pd.Timestamp.now(tz=config.TIMEZONE).floor("s")
    if arguments.demo:
        forecast_run = pd.Timestamp(config.DEMO_FORECAST_RUN).tz_convert(
            config.TIMEZONE
        )

    points, segment_map, segment_source = build_points()
    print(
        f"{len(points)} forecast points, {len(segment_map)} segments {segment_source}"
    )

    if arguments.demo:
        print("DEMO MODE: weather is SIMULATED, not a forecast")
        (output_dir / config.SIMULATED_WEATHER_MARKER_FILE).touch()
        forecast = simulated_forecast(points, forecast_run)
    else:
        forecast = sources.fetch_forecast(points)
    forecast["rail_temp_c"] = rail_model.estimate_rail_temp_c(
        forecast["air_temp_c"],
        forecast["radiation_wm2"],
        config.RAIL_REFLECTANCE,
        config.RAIL_H_EFF_W_M2K,
    ).round(1)

    point_tables = []
    for point in points.itertuples():
        hourly = forecast[forecast["point_id"] == point.point_id]
        table = rules.point_alerts(hourly, forecast_run, str(point.area))
        table.insert(0, "point_id", str(point.point_id))
        point_tables.append(table)
    alerts = rules.alerts_per_segment(
        pd.concat(point_tables, ignore_index=True), segment_map, forecast_run
    )

    points.to_csv(output_dir / "weather_points.csv", index=False)
    from_run_hour = forecast[forecast["time"] >= forecast_run.floor("h")]
    from_run_hour[FORECAST_COLUMNS].to_csv(output_dir / "forecast.csv", index=False)
    alerts.to_csv(output_dir / "alerts.csv", index=False)

    example = points[points["name"] == config.EXAMPLE_POINT_NAME].iloc[0]
    example_hourly = rules.with_rain_window(
        forecast[forecast["point_id"] == example["point_id"]]
    )
    example_window = rules.alert_window(example_hourly, forecast_run)
    chart_paths = charts.save_example_charts(
        example_hourly, example, example_window, output_dir, arguments.demo
    )

    print(
        f"forecast run {forecast_run.isoformat()}, {len(alerts)} alert rows written to {output_dir}"
    )
    if len(alerts) > 0:
        summary = alerts.groupby(["hazard", "level"])["segment_id"].nunique()
        print("segments with alerts, by hazard and level:")
        print(summary.to_string())
    print("charts: " + ", ".join(path.name for path in chart_paths))


if __name__ == "__main__":
    main()
