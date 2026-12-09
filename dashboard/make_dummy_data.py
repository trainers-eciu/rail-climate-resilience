"""
Write made-up input files for the dashboard into dashboard/data.

The files follow the shared file formats exactly, so real files can replace them without
code changes. Line geometry, forest zones, track reach, assets and station positions are
copied from the tree-fall layer output as stand-in data. Tree reach to the wires, hotspots, the
sensitivity table, the weather and the diagnostic train runs are made up. The weather
tells one story: a storm near Kaišiadorys, a heatwave in the middle of the line and heavy
rain near Klaipėda.
"""

import shutil

import geopandas as gpd
import numpy as np
import pandas as pd

import config

# storm on the second forecast day, strongest in the core stretch (km from Vilnius)
STORM_DAY_OFFSET = 1
STORM_KM = (50.0, 110.0)
STORM_CORE_KM = (70.0, 90.0)
STORM_CORE_GUST_MS = 27.0
STORM_EDGE_GUST_MS = 19.0
STORM_START_HOUR = 12
STORM_LENGTH_H = 8
# three hot days in the middle of the line, one stretch hot enough for the rail rule
HEAT_KM = (130.0, 230.0)
HOT_STRETCH_KM = (170.0, 190.0)
NORMAL_MAX_AIR_C = 24.0
HEAT_MAX_AIR_C = 32.0
HOT_STRETCH_MAX_AIR_C = 36.0
DAILY_AIR_RANGE_C = 16.0
# heavy rain near the coast on the third forecast day
RAIN_KM = (340.0, 380.0)
RAIN_DAY_OFFSET = 2
RAIN_START_HOUR = 2
RAIN_LENGTH_H = 8
RAIN_TOTAL_MM = 22.0
BASE_WIND_MS = 4.0
GUST_FACTOR = 1.5
PEAK_RADIATION_WM2 = 850.0
# rail model from the weather brief: rail = air + (1 - reflectance) * radiation / h_eff
RAIL_REFLECTANCE = 0.25
RAIL_H_EFF_WM2K = 40.0
COASTAL_STATIONS = ("Kretinga", "Klaipėda")
# share of the track reach that also reaches the wires, for segments with enough reach
MIN_REACH_FOR_WIRE_M = 50.0
WIRE_SHARE_RANGE = (0.3, 0.8)
HOTSPOT_COUNT = 15
# made-up effect of stricter cut-offs on the reach length, per extra metre of distance
SENSITIVITY_DROP_PER_M = 0.12
SENSITIVITY_DROP_TALL_ONLY = 0.10
# made-up diagnostic train log: (run_id, status, start, end, stopped at km or None)
DIAGNOSTIC_RUNS = [
    ("DR-2026-12", "done", "2026-06-03T08:00", "2026-06-03T16:30", None),
    ("DR-2026-13", "done", "2026-06-17T08:00", "2026-06-17T16:10", None),
    ("DR-2026-14", "done", "2026-07-01T08:00", "2026-07-01T16:40", None),
    ("DR-2026-15", "done", "2026-07-14T08:00", "2026-07-14T12:40", 210.0),
    ("DR-2026-16", "planned", "2026-07-28T08:00", "2026-07-28T16:30", None),
]


def in_range(km: float, km_range: tuple[float, float]) -> bool:
    return km_range[0] <= km <= km_range[1]


def make_segments(rng: np.random.Generator) -> gpd.GeoDataFrame:
    """Stand-in segments with made-up reach to the wires"""
    segments = gpd.read_file(config.DEMO_SOURCE_DIR / "segments.geojson")
    shares = rng.uniform(WIRE_SHARE_RANGE[0], WIRE_SHARE_RANGE[1], len(segments))
    has_wire_reach = segments["reach_m"] >= MIN_REACH_FOR_WIRE_M
    segments["reach_wire_m"] = (
        (segments["reach_m"] * shares).where(has_wire_reach, 0.0).round(1)
    )
    segments["tree_can_reach_wire"] = segments["reach_wire_m"] > 0
    return segments


def make_hotspots(
    segments: gpd.GeoDataFrame, hubs: gpd.GeoDataFrame, rng: np.random.Generator
) -> pd.DataFrame:
    """Top stretches by reach to the wires, named by the hub stations around them"""
    top = segments.sort_values("reach_wire_m", ascending=False).head(HOTSPOT_COUNT)
    hubs = hubs.sort_values("km")
    rows = []
    for rank, segment in enumerate(top.to_dict("records"), start=1):
        km_mid = (segment["km_start"] + segment["km_end"]) / 2
        half_length_km = segment["reach_wire_m"] / 2000
        before = hubs[hubs["km"] <= km_mid]["station"].iloc[-1]
        after = hubs[hubs["km"] > km_mid]["station"].iloc[0]
        midpoint = segment["geometry"].interpolate(0.5, normalized=True)
        rows.append(
            {
                "rank": rank,
                "segment_id": segment["segment_id"],
                "km_start": round(km_mid - half_length_km, 3),
                "km_end": round(km_mid + half_length_km, 3),
                "zone": segment["worst_zone"],
                "length_m": segment["reach_wire_m"],
                "lat": round(midpoint.y, 6),
                "lon": round(midpoint.x, 6),
                "nearest_station": segment["nearest_station"],
                "max_tree_height_m": segment["max_tree_height_m"],
                "min_tree_dist_m": round(rng.uniform(3, 8), 1),
                "location": f"between {before} and {after}",
                "reason": "reach_wire",
            }
        )
    return pd.DataFrame(rows)


def make_sensitivity(segments: gpd.GeoDataFrame) -> pd.DataFrame:
    """Made-up reach totals for stricter tree distance and height cut-offs"""
    route_km = segments["length_m"].sum() / 1000
    rows = []
    layers = [
        (config.SENSITIVITY_TRACK_LAYER, "reach_m"),
        (config.SENSITIVITY_WIRE_LAYER, "reach_wire_m"),
    ]
    for layer, column in layers:
        base_km = segments[column].sum() / 1000
        base_count = int((segments[column] > 0).sum())
        top5 = segments.sort_values(column, ascending=False)["segment_id"].head(5)
        for min_dist_m in [3, 4, 5]:
            for min_height_m in [3, 5]:
                factor = 1 - SENSITIVITY_DROP_PER_M * (min_dist_m - 3)
                if min_height_m == 5:
                    factor -= SENSITIVITY_DROP_TALL_ONLY
                reach_km = base_km * factor
                rows.append(
                    {
                        "min_dist_m": min_dist_m,
                        "min_height_m": min_height_m,
                        "layer": layer,
                        "reach_km": round(reach_km, 2),
                        "reach_pct": round(100 * reach_km / route_km, 2),
                        "n_segments": round(base_count * factor),
                        "top5_segment_ids": ";".join(top5),
                    }
                )
    return pd.DataFrame(rows)


def make_weather_points(segments: gpd.GeoDataFrame) -> pd.DataFrame:
    """Forecast points every few km along the line, each covering its nearest segments"""
    route_km = float(segments["km_end"].max())
    point_kms = list(np.arange(0, route_km, config.DEMO_POINT_SPACING_KM)) + [route_km]
    segment_mid_kms = ((segments["km_start"] + segments["km_end"]) / 2).to_numpy()
    nearest_point = np.abs(
        segment_mid_kms[:, None] - np.array(point_kms)[None, :]
    ).argmin(axis=1)
    rows = []
    for index, km in enumerate(point_kms):
        containing = segments[
            (segments["km_start"] <= km) & (segments["km_end"] >= km)
        ].iloc[0]
        fraction = (km - containing["km_start"]) / (
            containing["km_end"] - containing["km_start"]
        )
        location = containing.geometry.interpolate(fraction, normalized=True)
        covered = segments["segment_id"][nearest_point == index]
        station = containing["nearest_station"]
        rows.append(
            {
                "point_id": f"WP-{index + 1:02d}",
                "name": station,
                "lat": round(location.y, 5),
                "lon": round(location.x, 5),
                "km_from_vilnius": round(float(km), 1),
                "area": "coastal" if station in COASTAL_STATIONS else "inland",
                "segment_ids": f"{covered.iloc[0]}..{covered.iloc[-1]}",
            }
        )
    return pd.DataFrame(rows)


def point_forecast(
    km: float, times: pd.DatetimeIndex, rng: np.random.Generator
) -> pd.DataFrame:
    """Hourly made-up weather for one point"""
    run_date = times[0].date()
    hours = times.hour.to_numpy()
    day_offsets = np.array([(time.date() - run_date).days for time in times])

    max_air_c = NORMAL_MAX_AIR_C
    if in_range(km, HEAT_KM):
        max_air_c = HEAT_MAX_AIR_C
    if in_range(km, HOT_STRETCH_KM):
        max_air_c = HOT_STRETCH_MAX_AIR_C
    half_range = DAILY_AIR_RANGE_C / 2
    air_c = max_air_c - half_range + half_range * np.sin(2 * np.pi * (hours - 9) / 24)
    radiation = PEAK_RADIATION_WM2 * np.clip(np.sin(np.pi * (hours - 5) / 16), 0, None)

    gust_ms = BASE_WIND_MS * GUST_FACTOR + rng.normal(0, 1, len(times))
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


def first_hour_at_or_above(
    day: pd.DataFrame, column: str, threshold: float
) -> pd.Timestamp:
    return day[day[column] >= threshold]["time"].iloc[0]


def point_alerts(
    forecast: pd.DataFrame, area: str, forecast_run: pd.Timestamp
) -> list[dict]:
    """Daily alerts for one point, using the official criteria and the rail assumption"""
    forecast = forecast.copy()
    forecast["rain_12h_mm"] = forecast["precip_mm"].rolling(12, min_periods=1).sum()
    forecast["date"] = forecast["time"].dt.date
    severe_gust_ms = config.GUST_SEVERE_INLAND_MS
    if area == "coastal":
        severe_gust_ms = config.GUST_SEVERE_COASTAL_MS

    daily_max_air = forecast.groupby("date")["air_temp_c"].max()
    hot_days = list(daily_max_air[daily_max_air >= config.HEAT_DAY_C].index)
    heatwave = len(hot_days) >= config.HEATWAVE_MIN_DAYS

    # (hazard, column, [(level, threshold, rule)] from most to least severe, verified)
    checks = [
        (
            "wind",
            "gust_ms",
            [
                (3, severe_gust_ms, f"labai_smarkus_vejas_{severe_gust_ms:.0f}"),
                (2, config.GUST_HAZARDOUS_MS, "smarkus_vejas_15"),
            ],
            True,
        ),
        (
            "rain",
            "rain_12h_mm",
            [
                (3, config.RAIN_SEVERE_MM_12H, "labai_smarkus_lietus_50mm_12h"),
                (2, config.RAIN_HAZARDOUS_MM_12H, "smarkus_lietus_15mm_12h"),
            ],
            True,
        ),
        (
            "rail",
            "rail_temp_c",
            [(3, config.RAIL_SPEED_LIMIT_C, "rail_50c_team_assumption")],
            False,
        ),
    ]
    if heatwave:
        checks.append(
            ("heat", "air_temp_c", [(3, config.HEAT_DAY_C, "kaitra_3day")], True)
        )
    else:
        checks.append(
            ("heat", "air_temp_c", [(2, config.HEAT_DAY_C, "karstis_30")], True)
        )

    alerts = []
    for date, day in forecast.groupby("date"):
        for hazard, column, levels, verified in checks:
            value = day[column].max()
            for level, threshold, rule in levels:
                if value < threshold:
                    continue
                first_hour = first_hour_at_or_above(day, column, threshold)
                alerts.append(
                    {
                        "date": date,
                        "hazard": hazard,
                        "level": level,
                        "value": round(value, 1),
                        "threshold": threshold,
                        "rule": rule,
                        "verified": verified,
                        "forecast_run": forecast_run,
                        "lead_time_h": (first_hour - forecast_run).total_seconds()
                        / 3600,
                    }
                )
                break
    return alerts


def make_weather(
    points: pd.DataFrame, segments: gpd.GeoDataFrame, rng: np.random.Generator
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hourly forecast per point and the alerts it triggers, copied to every covered segment"""
    forecast_run = pd.Timestamp(config.DEMO_FORECAST_RUN).tz_convert(config.TIMEZONE)
    times = pd.date_range(forecast_run, periods=config.DEMO_FORECAST_HOURS, freq="h")
    segment_ids = list(segments["segment_id"])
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


def make_diagnostic_runs(route_km: float) -> pd.DataFrame:
    rows = []
    for run_id, status, start, end, stopped_at_km in DIAGNOSTIC_RUNS:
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


def main() -> None:
    rng = np.random.default_rng(config.DEMO_SEED)
    out = config.DATA_DIR
    out.mkdir(exist_ok=True)

    segments = make_segments(rng)
    hubs = gpd.read_file(config.DEMO_SOURCE_DIR / "hubs.geojson")
    segments.to_file(out / "segments.geojson", driver="GeoJSON", COORDINATE_PRECISION=6)
    make_hotspots(segments, hubs, rng).to_csv(out / "hotspots.csv", index=False)
    make_sensitivity(segments).to_csv(out / "sensitivity.csv", index=False)
    for stand_in_file in ["assets.geojson", "hubs.geojson"]:
        shutil.copyfile(config.DEMO_SOURCE_DIR / stand_in_file, out / stand_in_file)

    points = make_weather_points(segments)
    forecast, alerts = make_weather(points, segments, rng)
    points.to_csv(out / "weather_points.csv", index=False)
    forecast.to_csv(out / "forecast.csv", index=False)
    alerts.to_csv(out / "alerts.csv", index=False)

    make_diagnostic_runs(float(segments["km_end"].max())).to_csv(
        out / "diagnostic_runs.csv", index=False
    )
    (out / config.DEMO_MARKER_FILE).write_text(
        "All files in this folder are made-up demo data. Delete this file when using real data.\n"
    )
    (out / config.SIMULATED_WEATHER_MARKER_FILE).write_text(
        "The weather files in this folder are simulated. Delete this file when using a real forecast.\n"
    )
    print(f"Demo data written to {out}")


if __name__ == "__main__":
    main()
