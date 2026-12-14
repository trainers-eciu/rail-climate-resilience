"""Read the dashboard input files from one folder and check their columns"""

from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd
import pandas as pd

import config
from sensors import READING_COLUMNS, SENSOR_COLUMNS

SEGMENT_COLUMNS = [
    "segment_id",
    "km_start",
    "km_end",
    "length_m",
    "zone1_m",
    "zone2_m",
    "zone3_m",
    "worst_zone",
    "min_forest_dist_m",
    "nearest_station",
    "max_tree_height_m",
    "tree_can_reach",
    "reach_m",
]
HOTSPOT_COLUMNS = [
    "rank",
    "segment_id",
    "km_start",
    "km_end",
    "zone",
    "length_m",
    "lat",
    "lon",
    "nearest_station",
    "max_tree_height_m",
    "min_tree_dist_m",
    "location",
    "reason",
]
ASSET_COLUMNS = ["asset_type", "osm_id", "name", "segment_id", "km", "dist_to_track_m"]
SENSITIVITY_COLUMNS = [
    "min_dist_m",
    "min_height_m",
    "layer",
    "reach_km",
    "reach_pct",
    "n_segments",
    "top5_segment_ids",
]
ALERT_COLUMNS = [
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
WEATHER_POINT_COLUMNS = [
    "point_id",
    "name",
    "lat",
    "lon",
    "km_from_vilnius",
    "area",
    "segment_ids",
]
DIAGNOSTIC_RUN_COLUMNS = [
    "run_id",
    "status",
    "start_time",
    "end_time",
    "km_start",
    "km_end",
]
STATION_COLUMNS = ["station", "km"]


@dataclass
class DashboardData:
    segments: gpd.GeoDataFrame
    hotspots: pd.DataFrame
    assets: gpd.GeoDataFrame
    sensitivity: pd.DataFrame
    alerts: pd.DataFrame
    forecast: pd.DataFrame
    weather_points: pd.DataFrame
    diagnostic_runs: pd.DataFrame
    stations: pd.DataFrame | None
    is_demo: bool
    is_simulated_weather: bool
    is_demo_run_log: bool
    replay_text: str | None
    sensors: pd.DataFrame | None = None
    sensor_readings: pd.DataFrame | None = None
    is_simulated_sensors: bool = False
    notes: list[str] = field(default_factory=list)


def check_columns(table: pd.DataFrame, file_name: str, expected: list[str]) -> None:
    missing = [column for column in expected if column not in table.columns]
    if missing:
        raise ValueError(f"{file_name} is missing columns: {', '.join(missing)}")


def to_local_time(values: pd.Series) -> pd.Series:
    return pd.to_datetime(values, utc=True).dt.tz_convert(config.TIMEZONE)


def load_sensors(
    data_dir: Path, segment_ids: pd.Series
) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """
    Sensor positions and readings, or (None, None) when the folder has no sensor files.

    Raises ValueError when only one of the two files exists, when a column is missing,
    or when a sensor stands on an unknown segment or a reading names an unknown sensor.
    Positions get lat and lon columns, reading times are converted to local time.
    """
    sensors_file = data_dir / "sensors.geojson"
    readings_file = data_dir / "sensor_readings.csv"
    if not sensors_file.exists() and not readings_file.exists():
        return None, None
    if not sensors_file.exists() or not readings_file.exists():
        raise ValueError(
            "sensors.geojson and sensor_readings.csv must both be present, or neither"
        )
    positions = gpd.read_file(sensors_file)
    check_columns(positions, "sensors.geojson", SENSOR_COLUMNS)
    unknown_segments = sorted(set(positions["segment_id"]) - set(segment_ids))
    if unknown_segments:
        raise ValueError(
            "sensors.geojson has segment IDs that are not in segments.geojson: "
            + ", ".join(unknown_segments)
        )
    sensors = pd.DataFrame(positions.drop(columns="geometry"))
    sensors["lat"] = positions.geometry.y
    sensors["lon"] = positions.geometry.x

    readings = pd.read_csv(readings_file)
    check_columns(readings, "sensor_readings.csv", READING_COLUMNS)
    unknown_sensors = sorted(set(readings["sensor_id"]) - set(sensors["sensor_id"]))
    if unknown_sensors:
        raise ValueError(
            "sensor_readings.csv has sensors that are not in sensors.geojson: "
            + ", ".join(unknown_sensors)
        )
    readings["time"] = to_local_time(readings["time"])
    return sensors, readings


def load_data(data_dir: Path) -> DashboardData:
    """
    Load all input files from data_dir.

    Raises ValueError when a file lacks a contract column, or when an alert names a
    segment that is not in segments.geojson (it would otherwise get a wrong priority).
    Without reach to the wires, reach to the track stands in for it and a note says so.
    The station positions (hubs.geojson) are optional and only used for place names.
    Marker files label the data: made up, simulated weather, a made-up run log, or a
    weather replay whose marker text names the event, or simulated sensor data. The
    sensor files are optional, see load_sensors.
    """
    notes = []

    segments = gpd.read_file(data_dir / "segments.geojson").sort_values("km_start")
    check_columns(segments, "segments.geojson", SEGMENT_COLUMNS)
    if "tree_can_reach_wire" not in segments.columns:
        segments["tree_can_reach_wire"] = segments["tree_can_reach"]
        segments["reach_wire_m"] = segments["reach_m"]
        notes.append(
            "Reach to the wires is missing, reach to the track is used instead."
        )

    hotspots = pd.read_csv(data_dir / "hotspots.csv")
    check_columns(hotspots, "hotspots.csv", HOTSPOT_COLUMNS)

    assets = gpd.read_file(data_dir / "assets.geojson")
    check_columns(assets, "assets.geojson", ASSET_COLUMNS)

    sensitivity = pd.read_csv(data_dir / "sensitivity.csv")
    check_columns(sensitivity, "sensitivity.csv", SENSITIVITY_COLUMNS)

    alerts = pd.read_csv(data_dir / "alerts.csv")
    check_columns(alerts, "alerts.csv", ALERT_COLUMNS)
    unknown_ids = sorted(set(alerts["segment_id"]) - set(segments["segment_id"]))
    if unknown_ids:
        raise ValueError(
            "alerts.csv has segment IDs that are not in segments.geojson: "
            + ", ".join(unknown_ids[:5])
        )
    alerts["date"] = pd.to_datetime(alerts["date"]).dt.date
    alerts["forecast_run"] = to_local_time(alerts["forecast_run"])

    forecast = pd.read_csv(data_dir / "forecast.csv")
    check_columns(forecast, "forecast.csv", FORECAST_COLUMNS)
    forecast["time"] = to_local_time(forecast["time"])

    weather_points = pd.read_csv(data_dir / "weather_points.csv")
    check_columns(weather_points, "weather_points.csv", WEATHER_POINT_COLUMNS)

    diagnostic_runs = pd.read_csv(data_dir / "diagnostic_runs.csv")
    check_columns(diagnostic_runs, "diagnostic_runs.csv", DIAGNOSTIC_RUN_COLUMNS)
    diagnostic_runs["start_time"] = to_local_time(diagnostic_runs["start_time"])
    diagnostic_runs["end_time"] = to_local_time(diagnostic_runs["end_time"])

    stations = None
    stations_file = data_dir / "hubs.geojson"
    if stations_file.exists():
        stations = pd.DataFrame(gpd.read_file(stations_file).drop(columns="geometry"))
        check_columns(stations, "hubs.geojson", STATION_COLUMNS)
    else:
        notes.append(
            "Station positions (hubs.geojson) are missing, places use the nearest station."
        )

    replay_text = None
    replay_file = data_dir / config.REPLAY_MARKER_FILE
    if replay_file.exists():
        replay_text = replay_file.read_text().strip()

    sensors, sensor_readings = load_sensors(data_dir, segments["segment_id"])

    return DashboardData(
        segments=segments,
        hotspots=hotspots,
        assets=assets,
        sensitivity=sensitivity,
        alerts=alerts,
        forecast=forecast,
        weather_points=weather_points,
        diagnostic_runs=diagnostic_runs,
        stations=stations,
        is_demo=(data_dir / config.DEMO_MARKER_FILE).exists(),
        is_simulated_weather=(data_dir / config.SIMULATED_WEATHER_MARKER_FILE).exists(),
        is_demo_run_log=(data_dir / config.DEMO_RUN_LOG_MARKER_FILE).exists(),
        replay_text=replay_text,
        sensors=sensors,
        sensor_readings=sensor_readings,
        is_simulated_sensors=(data_dir / config.SIMULATED_SENSORS_MARKER_FILE).exists(),
        notes=notes,
    )
