"""Input data: the shared segment file and the Open-Meteo forecast"""

import config
import geo
import geopandas as gpd
import pandas as pd
import requests

OPEN_METEO_TO_COLUMN = {
    "temperature_2m": "air_temp_c",
    "wind_speed_10m": "wind_ms",
    "wind_gusts_10m": "gust_ms",
    "precipitation": "precip_mm",
    "shortwave_radiation": "radiation_wm2",
}


def load_segments() -> tuple[pd.DataFrame, str]:
    """
    Segment centres (segment_id, km_mid, lat, lon) and a note on where they came from.

    Uses the shared segment file when it exists. Each centre is the midpoint along the
    segment's line, measured in a metric CRS. Without the file, centres are estimated from
    the hub stations.
    """
    if not config.SEGMENTS_PATH.exists():
        segments = geo.estimate_segments(
            config.HUB_STATIONS,
            config.LINE_LENGTH_KM,
            config.SEGMENT_LENGTH_KM,
            config.SEGMENT_ID_PREFIX,
            config.SEGMENT_ID_DIGITS,
        )
        return segments, "estimated from hub stations (segment file not found)"

    shared = gpd.read_file(config.SEGMENTS_PATH)
    shared = shared.sort_values(config.SEGMENT_ID_COLUMN).reset_index(drop=True)
    metric = shared.to_crs(config.METRIC_CRS)
    lengths_km = metric.geometry.length / 1000
    km_mid = lengths_km.cumsum() - lengths_km / 2
    midpoints = gpd.GeoSeries(
        metric.geometry.interpolate(0.5, normalized=True), crs=config.METRIC_CRS
    ).to_crs(config.SHARED_CRS)
    segments = pd.DataFrame(
        {
            "segment_id": shared[config.SEGMENT_ID_COLUMN].to_numpy(),
            "km_mid": km_mid.to_numpy(),
            "lat": midpoints.y.to_numpy(),
            "lon": midpoints.x.to_numpy(),
        }
    )
    return segments, f"read from {config.SEGMENTS_PATH.name}"


def fetch_forecast(points: pd.DataFrame) -> pd.DataFrame:
    """
    Hourly Open-Meteo forecast for all points in one request.

    Returns one row per point and hour with point_id, time (Europe/Vilnius) and the
    columns in OPEN_METEO_TO_COLUMN. Times are requested as Unix seconds, so they stay
    unambiguous around daylight-saving changes.
    """
    params = {
        "latitude": ",".join(f"{lat:.4f}" for lat in points["lat"]),
        "longitude": ",".join(f"{lon:.4f}" for lon in points["lon"]),
        "hourly": ",".join(config.HOURLY_VARIABLES),
        "wind_speed_unit": "ms",
        "forecast_days": config.FORECAST_DAYS,
        "past_days": config.PAST_DAYS,
        "timezone": config.TIMEZONE,
        "timeformat": "unixtime",
    }
    response = requests.get(
        config.OPEN_METEO_FORECAST_URL, params=params, timeout=config.REQUEST_TIMEOUT_S
    )
    response.raise_for_status()
    locations = response.json()
    if isinstance(locations, dict):
        locations = [locations]

    tables = []
    for point_id, location in zip(points["point_id"], locations, strict=True):
        hourly = location["hourly"]
        table = pd.DataFrame(
            {column: hourly[name] for name, column in OPEN_METEO_TO_COLUMN.items()}
        )
        table.insert(
            0,
            "time",
            pd.to_datetime(hourly["time"], unit="s", utc=True).tz_convert(
                config.TIMEZONE
            ),
        )
        table.insert(0, "point_id", point_id)
        tables.append(table)
    return pd.concat(tables, ignore_index=True)
