"""
Fill one folder per scenario in dashboard/data with the demo inputs.

Every scenario gets the real tree-fall output, copied unchanged. The weather is either a
real replay of a past forecast (a storm and a heatwave) or a simulated local storm, made
so that only part of the line is hit. The diagnostic run logs are made up, because no open
source has one. Every scenario also gets simulated sensors, made from its own forecast.
Marker files tell the app what each folder holds.
"""

import shutil
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

import config
import sensors
from places import range_label, stations_from_table

TREE_FILES = [
    "segments.geojson",
    "hotspots.csv",
    "sensitivity.csv",
    "assets.geojson",
    "hubs.geojson",
]
WEATHER_FILES = ["alerts.csv", "forecast.csv", "weather_points.csv"]
# the simulated storm uses the forecast points of the real storm replay
SIMULATED_POINTS_SOURCE = "storm_2024"
SIMULATED_FOLDER = "local_storm"
SIMULATED_SEED = 42

# made-up diagnostic train logs per scenario: (run_id, status, start, end, stopped at km
# or None for the whole line). Each log puts its event between two runs
DIAGNOSTIC_RUNS = {
    "storm_2024": [
        ("DR-2024-13", "done", "2024-06-26T08:00", "2024-06-26T16:30", None),
        ("DR-2024-14", "done", "2024-07-10T08:00", "2024-07-10T16:40", None),
        ("DR-2024-15", "done", "2024-07-24T08:00", "2024-07-24T16:20", None),
        ("DR-2024-16", "planned", "2024-08-07T08:00", "2024-08-07T16:30", None),
    ],
    "heatwave_2026": [
        ("DR-2026-10", "done", "2026-05-27T08:00", "2026-05-27T16:30", None),
        ("DR-2026-11", "done", "2026-06-10T08:00", "2026-06-10T16:20", None),
        ("DR-2026-12", "done", "2026-06-24T08:00", "2026-06-24T16:40", None),
        ("DR-2026-13", "planned", "2026-07-08T08:00", "2026-07-08T16:30", None),
    ],
    "local_storm": [
        ("DR-2026-13", "done", "2026-06-17T08:00", "2026-06-17T16:10", None),
        ("DR-2026-14", "done", "2026-07-01T08:00", "2026-07-01T16:40", None),
        ("DR-2026-15", "done", "2026-07-14T08:00", "2026-07-14T12:40", 210.0),
        ("DR-2026-16", "planned", "2026-07-28T08:00", "2026-07-28T16:30", None),
    ],
}

# simulated storm on the second forecast day, strongest in the core stretch (km from Vilnius)
STORM_DAY_OFFSET = 1
STORM_KM = (50.0, 110.0)
STORM_CORE_KM = (70.0, 90.0)
STORM_CORE_GUST_MS = 27.0
STORM_EDGE_GUST_MS = 19.0
STORM_START_HOUR = 12
STORM_LENGTH_H = 8
# simulated heavy rain near the coast on the third forecast day
RAIN_KM = (340.0, 380.0)
RAIN_DAY_OFFSET = 2
RAIN_START_HOUR = 2
RAIN_LENGTH_H = 8
RAIN_TOTAL_MM = 22.0
# calm summer weather everywhere else: warmer inland, cooler at the coast, with a small
# random difference per point and per day, so every forecast point looks different
MAX_AIR_INLAND_C = 26.0
MAX_AIR_COAST_C = 21.0
COAST_KM = 376.0
POINT_SPREAD_C = 0.8
DAY_SPREAD_C = 1.0
DAILY_AIR_RANGE_C = 14.0
# hour-to-hour noise, different per point (some places smooth, most jagged): the air
# noise and gust noise scale and the cloudiness that cuts the sun are drawn per point
AIR_NOISE_RANGE_C = (0.2, 1.5)
GUST_NOISE_RANGE_MS = (0.5, 2.0)
CLOUDINESS_RANGE = (0.0, 0.7)
BASE_WIND_MS = 4.0
GUST_FACTOR = 1.5
PEAK_RADIATION_WM2 = 850.0
# rail model copied from the weather engine (RAIL_REFLECTANCE, RAIL_H_EFF_W_M2K in
# weather/config.py): rail = air + (1 - reflectance) * radiation / h_eff. Keep in step
# by hand, the simulated storm does not import the weather engine
RAIL_REFLECTANCE = 0.25
RAIL_H_EFF_WM2K = 40.0


def in_range(km: float, km_range: tuple[float, float]) -> bool:
    return km_range[0] <= km <= km_range[1]


def make_diagnostic_runs(scenario: str, route_km: float) -> pd.DataFrame:
    rows = []
    for run_id, status, start, end, stopped_at_km in DIAGNOSTIC_RUNS[scenario]:
        km_end = route_km if stopped_at_km is None else stopped_at_km
        rows.append(
            {
                "run_id": run_id,
                "status": status,
                "start_time": pd.Timestamp(start, tz=config.TIMEZONE),
                "end_time": pd.Timestamp(end, tz=config.TIMEZONE),
                "km_start": 0.0,
                "km_end": round(km_end, 3),
            }
        )
    return pd.DataFrame(rows)


def point_forecast(
    km: float, times: pd.DatetimeIndex, rng: np.random.Generator
) -> pd.DataFrame:
    """Hourly simulated weather for one point: calm, with the storm or rain if it is in range"""
    run_date = times[0].date()
    hours = times.hour.to_numpy()
    day_offsets = np.array([(time.date() - run_date).days for time in times])

    share_to_coast = min(km / COAST_KM, 1.0)
    point_max_c = MAX_AIR_INLAND_C + share_to_coast * (
        MAX_AIR_COAST_C - MAX_AIR_INLAND_C
    )
    point_max_c += rng.normal(0, POINT_SPREAD_C)
    day_shift_c = rng.normal(0, DAY_SPREAD_C, day_offsets.max() + 1)[day_offsets]
    half_range = DAILY_AIR_RANGE_C / 2
    daily_cycle = half_range * np.sin(2 * np.pi * (hours - 9) / 24)
    air_noise_c = rng.normal(
        0, rng.uniform(AIR_NOISE_RANGE_C[0], AIR_NOISE_RANGE_C[1]), len(times)
    )
    air_c = point_max_c + day_shift_c - half_range + daily_cycle + air_noise_c
    clear_sky = PEAK_RADIATION_WM2 * np.clip(np.sin(np.pi * (hours - 5) / 16), 0, None)
    cloudiness = rng.uniform(CLOUDINESS_RANGE[0], CLOUDINESS_RANGE[1])
    radiation = clear_sky * rng.uniform(1 - cloudiness, 1, len(times))

    gust_noise_ms = rng.uniform(GUST_NOISE_RANGE_MS[0], GUST_NOISE_RANGE_MS[1])
    gust_ms = BASE_WIND_MS * GUST_FACTOR + rng.normal(0, gust_noise_ms, len(times))
    storm_gust_ms = 0.0
    if in_range(km, STORM_KM):
        storm_gust_ms = STORM_EDGE_GUST_MS
    if in_range(km, STORM_CORE_KM):
        storm_gust_ms = STORM_CORE_GUST_MS
    storm_hours = (day_offsets == STORM_DAY_OFFSET) & (hours >= STORM_START_HOUR)
    storm_hours &= hours < STORM_START_HOUR + STORM_LENGTH_H
    storm_shape = np.sin(np.pi * (hours - STORM_START_HOUR + 0.5) / STORM_LENGTH_H)
    gust_ms = np.where(
        storm_hours, np.maximum(gust_ms, storm_gust_ms * storm_shape), gust_ms
    )

    precip_mm = np.zeros(len(times))
    if in_range(km, RAIN_KM):
        rain_hours = (day_offsets == RAIN_DAY_OFFSET) & (hours >= RAIN_START_HOUR)
        rain_hours &= hours < RAIN_START_HOUR + RAIN_LENGTH_H
        precip_mm[rain_hours] = RAIN_TOTAL_MM / RAIN_LENGTH_H

    rail_c = air_c + (1 - RAIL_REFLECTANCE) * radiation / RAIL_H_EFF_WM2K
    return pd.DataFrame(
        {
            "time": times,
            "air_temp_c": air_c.round(1),
            "wind_ms": (gust_ms / GUST_FACTOR).round(1),
            "gust_ms": gust_ms.round(1),
            "precip_mm": precip_mm.round(1),
            "radiation_wm2": radiation.round(0),
            "rail_temp_c": rail_c.round(1),
        }
    )


def point_alerts(
    forecast: pd.DataFrame, area: str, forecast_run: pd.Timestamp
) -> list[dict]:
    """Daily wind and rain alerts for one point, using the official criteria"""
    forecast = forecast.copy()
    forecast["rain_12h_mm"] = forecast["precip_mm"].rolling(12, min_periods=1).sum()
    forecast["date"] = forecast["time"].dt.date
    severe_gust_ms = config.GUST_SEVERE_INLAND_MS
    if area == "coastal":
        severe_gust_ms = config.GUST_SEVERE_COASTAL_MS

    # the thresholds are the official criteria in dashboard/config.py, the same values as
    # the weather engine (weather/config.py). (hazard, column, [(level, threshold, rule)])
    # from most to least severe
    checks = [
        (
            "wind",
            "gust_ms",
            [
                (3, severe_gust_ms, f"labai_smarkus_vejas_{severe_gust_ms:.0f}"),
                (2, config.GUST_HAZARDOUS_MS, "smarkus_vejas_15"),
            ],
        ),
        (
            "rain",
            "rain_12h_mm",
            [
                (3, config.RAIN_SEVERE_MM_12H, "labai_smarkus_lietus_50mm_12h"),
                (2, config.RAIN_HAZARDOUS_MM_12H, "smarkus_lietus_15mm_12h"),
            ],
        ),
    ]
    alerts = []
    for date, day in forecast.groupby("date"):
        for hazard, column, levels in checks:
            value = day[column].max()
            for level, threshold, rule in levels:
                if value < threshold:
                    continue
                first_hour = day[day[column] >= threshold]["time"].iloc[0]
                alerts.append(
                    {
                        "date": date,
                        "hazard": hazard,
                        "level": level,
                        "value": round(value, 1),
                        "threshold": threshold,
                        "rule": rule,
                        "verified": True,
                        "forecast_run": forecast_run,
                        "lead_time_h": (first_hour - forecast_run).total_seconds()
                        / 3600,
                    }
                )
                break
    return alerts


def make_simulated_weather(
    points: pd.DataFrame, segment_ids: list[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hourly forecast per point and the alerts it triggers, copied to every covered segment"""
    rng = np.random.default_rng(SIMULATED_SEED)
    forecast_run = pd.Timestamp(config.DEMO_FORECAST_RUN).tz_convert(config.TIMEZONE)
    times = pd.date_range(forecast_run, periods=config.DEMO_FORECAST_HOURS, freq="h")
    forecasts = []
    alert_rows = []
    for point in points.to_dict("records"):
        forecast = point_forecast(point["km_from_vilnius"], times, rng)
        first_id, last_id = point["segment_ids"].split("..")
        covered = segment_ids[
            segment_ids.index(first_id) : segment_ids.index(last_id) + 1
        ]
        for alert in point_alerts(forecast, point["area"], forecast_run):
            for segment_id in covered:
                alert_rows.append(
                    {"segment_id": segment_id, "point_id": point["point_id"]} | alert
                )
        forecast.insert(0, "point_id", point["point_id"])
        forecasts.append(forecast)
    return pd.concat(forecasts), pd.DataFrame(alert_rows)


def observed_rail_peak_c(folder_name: str) -> float | None:
    """Highest rail estimate from the weather that really happened, None for simulated weather"""
    if folder_name not in config.DEMO_REPLAYS:
        return None
    snapshot = config.DEMO_REPLAYS[folder_name][0]
    table = pd.read_csv(
        config.WEATHER_SNAPSHOTS_DIR / snapshot / config.OBSERVED_RAIL_FILE
    )
    central = table[table["case"] == config.OBSERVED_RAIL_CASE]
    return float(central["highest_rail_c"].iloc[0])


def sensor_positions(
    segments: gpd.GeoDataFrame, hotspots: pd.DataFrame, hubs: gpd.GeoDataFrame
) -> gpd.GeoDataFrame:
    """
    The simulated sensors at their segment midpoints, named by place.

    Wind stations take the place name of their tree hotspot, the others are named by the
    stations around them. Culverts are hand-picked, so they are marked illustrative.
    """
    stations = stations_from_table(pd.DataFrame(hubs.drop(columns="geometry")))
    by_segment = {row["segment_id"]: row for row in segments.to_dict("records")}
    hotspot_places = dict(zip(hotspots["segment_id"], hotspots["location"]))
    rows = []
    points = []
    for sensor_id, sensor_type, segment_id, _ in config.DEMO_SENSORS:
        segment = by_segment[segment_id]
        location = hotspot_places.get(segment_id)
        if location is None:
            location = range_label(stations, segment["km_start"], segment["km_end"])
        rows.append(
            {
                "sensor_id": sensor_id,
                "sensor_type": sensor_type,
                "segment_id": segment_id,
                "location": location,
                "unit": config.SENSOR_UNITS[sensor_type],
                "illustrative": sensor_type == "water",
                "simulated": True,
            }
        )
        points.append(segment["geometry"].interpolate(0.5, normalized=True))
    return gpd.GeoDataFrame(rows, geometry=points, crs=segments.crs)


def sensor_readings(
    positions: pd.DataFrame,
    forecast: pd.DataFrame,
    weather_points: pd.DataFrame,
    rail_scale: float,
) -> pd.DataFrame:
    """
    Hourly readings of every sensor from its forecast point, over the whole forecast plus
    SENSOR_HISTORY_H calm hours before the forecast run
    """
    rng = np.random.default_rng(config.SENSOR_SEED)
    factors = {sensor[0]: sensor[3] for sensor in config.DEMO_SENSORS}
    readings = []
    for sensor in positions.to_dict("records"):
        point_id = sensors.point_of_segment(weather_points, sensor["segment_id"])[
            "point_id"
        ]
        point = sensors.with_history(
            forecast[forecast["point_id"] == point_id], config.SENSOR_HISTORY_H
        )
        sensor_type = sensor["sensor_type"]
        noise = config.SENSOR_NOISE[sensor_type]
        if sensor_type == "wind":
            values = sensors.wind_readings(
                point["gust_ms"].to_numpy(), factors[sensor["sensor_id"]], noise, rng
            )
        elif sensor_type == "rail":
            values = sensors.rail_readings(
                point["rail_temp_c"].to_numpy(), rail_scale, noise, rng
            )
        else:
            values = sensors.water_levels(
                point["precip_mm"].to_numpy(),
                config.WATER_GAIN_PCT_PER_MM,
                config.WATER_DRAIN_SHARE_PER_H,
                config.WATER_MAX_PCT,
            )
        readings.append(
            pd.DataFrame(
                {
                    "sensor_id": sensor["sensor_id"],
                    "time": point["time"].to_numpy(),
                    "value": np.round(values, 1),
                    "unit": sensor["unit"],
                    "simulated": True,
                }
            )
        )
    return pd.concat(readings, ignore_index=True)


def write_sensors(out: Path, segments: gpd.GeoDataFrame) -> None:
    """Simulated sensor positions, readings and marker for one scenario folder"""
    positions = sensor_positions(
        segments,
        pd.read_csv(out / "hotspots.csv"),
        gpd.read_file(out / "hubs.geojson"),
    )
    forecast = pd.read_csv(out / "forecast.csv")
    forecast["time"] = pd.to_datetime(forecast["time"], utc=True).dt.tz_convert(
        config.TIMEZONE
    )
    weather_points = pd.read_csv(out / "weather_points.csv")
    rail_scale = 1.0
    observed_peak_c = observed_rail_peak_c(out.name)
    if observed_peak_c is not None:
        rail_scale = sensors.observed_rail_scale(
            forecast["rail_temp_c"], observed_peak_c
        )
    readings = sensor_readings(positions, forecast, weather_points, rail_scale)
    positions.to_file(out / "sensors.geojson", driver="GeoJSON")
    readings.to_csv(out / "sensor_readings.csv", index=False)
    (out / config.SIMULATED_SENSORS_MARKER_FILE).write_text(
        "The sensor files in this folder are simulated sensor data, made from the "
        "forecast. Delete this file when using real sensor readings.\n"
    )


def fresh_folder(folder: Path) -> None:
    """Empty scenario folder, so no marker of an older run is left behind"""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)


def main() -> None:
    segments = gpd.read_file(config.DEMO_TREE_SOURCE_DIR / "segments.geojson")
    route_km = float(segments["km_end"].max())
    run_log_note = (
        "The diagnostic run log in this folder is made up. Delete this file when using "
        "a real run log.\n"
    )

    for folder_name in config.SCENARIOS.values():
        out = config.DATA_DIR / folder_name
        fresh_folder(out)
        for name in TREE_FILES:
            shutil.copyfile(config.DEMO_TREE_SOURCE_DIR / name, out / name)
        make_diagnostic_runs(folder_name, route_km).to_csv(
            out / "diagnostic_runs.csv", index=False
        )
        (out / config.DEMO_RUN_LOG_MARKER_FILE).write_text(run_log_note)

    for folder_name, (snapshot, replay_text) in config.DEMO_REPLAYS.items():
        out = config.DATA_DIR / folder_name
        for name in WEATHER_FILES:
            shutil.copyfile(config.WEATHER_SNAPSHOTS_DIR / snapshot / name, out / name)
        (out / config.REPLAY_MARKER_FILE).write_text(replay_text + "\n")

    out = config.DATA_DIR / SIMULATED_FOLDER
    points_source = config.DATA_DIR / SIMULATED_POINTS_SOURCE / "weather_points.csv"
    points = pd.read_csv(points_source)
    forecast, alerts = make_simulated_weather(points, list(segments["segment_id"]))
    points.to_csv(out / "weather_points.csv", index=False)
    forecast.to_csv(out / "forecast.csv", index=False)
    alerts.to_csv(out / "alerts.csv", index=False)
    (out / config.SIMULATED_WEATHER_MARKER_FILE).write_text(
        "The weather files in this folder are simulated. Delete this file when using a "
        "real forecast.\n"
    )
    for folder_name in config.SCENARIOS.values():
        write_sensors(config.DATA_DIR / folder_name, segments)
    print(f"Demo data written to {config.DATA_DIR}")


if __name__ == "__main__":
    main()
