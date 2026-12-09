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
        "models": config.WEATHER_MODEL,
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


def fetch_previous_runs(
    points: pd.DataFrame, first_date: str, last_date: str, max_lead_days: int
) -> pd.DataFrame:
    """
    Archived past forecasts for all points, from Open-Meteo's previous-runs API.

    Returns one row per point, hour and lead day with point_id, time (Europe/Vilnius),
    lead_day and the columns in OPEN_METEO_TO_COLUMN. Lead day N holds the value that was
    forecast N x 24 h before that hour, lead day 0 the most recent forecast. Hours the
    archive does not cover are dropped. One request per point, because a single request
    for all points is too large for the archive.
    """
    hourly_names = []
    for lead_day in range(max_lead_days + 1):
        for name in config.HOURLY_VARIABLES:
            hourly_names.append(archive_name(name, lead_day))

    tables = []
    for point in points.itertuples():
        params = {
            "latitude": f"{point.lat:.4f}",
            "longitude": f"{point.lon:.4f}",
            "hourly": ",".join(hourly_names),
            "wind_speed_unit": "ms",
            "start_date": first_date,
            "end_date": last_date,
            "timezone": config.TIMEZONE,
            "timeformat": "unixtime",
            "models": config.WEATHER_MODEL,
        }
        response = requests.get(
            config.OPEN_METEO_PREVIOUS_RUNS_URL,
            params=params,
            timeout=config.REPLAY_REQUEST_TIMEOUT_S,
        )
        response.raise_for_status()
        hourly = response.json()["hourly"]
        times = pd.to_datetime(hourly["time"], unit="s", utc=True).tz_convert(
            config.TIMEZONE
        )
        for lead_day in range(max_lead_days + 1):
            table = pd.DataFrame(
                {
                    column: hourly[archive_name(name, lead_day)]
                    for name, column in OPEN_METEO_TO_COLUMN.items()
                }
            )
            table.insert(0, "lead_day", lead_day)
            table.insert(0, "time", times)
            table.insert(0, "point_id", str(point.point_id))
            tables.append(table.dropna())
    return pd.concat(tables, ignore_index=True)


def archive_name(variable: str, lead_day: int) -> str:
    """Archive variable name: plain for lead day 0, else "<variable>_previous_day<N>\""""
    if lead_day == 0:
        return variable
    return f"{variable}_previous_day{lead_day}"


def fetch_reanalysis(
    points: pd.DataFrame, first_date: str, last_date: str
) -> pd.DataFrame:
    """
    ERA5 reanalysis for all points, from Open-Meteo's historical weather API.

    Returns one row per point and hour with point_id, time (Europe/Vilnius) and the
    columns in OPEN_METEO_TO_COLUMN. Used as an independent "observed" in the replay.
    """
    tables = []
    for point in points.itertuples():
        params = {
            "latitude": f"{point.lat:.4f}",
            "longitude": f"{point.lon:.4f}",
            "hourly": ",".join(config.HOURLY_VARIABLES),
            "wind_speed_unit": "ms",
            "start_date": first_date,
            "end_date": last_date,
            "timezone": config.TIMEZONE,
            "timeformat": "unixtime",
            "models": config.REANALYSIS_MODEL,
        }
        response = requests.get(
            config.OPEN_METEO_REANALYSIS_URL,
            params=params,
            timeout=config.REPLAY_REQUEST_TIMEOUT_S,
        )
        response.raise_for_status()
        hourly = response.json()["hourly"]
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
        table.insert(0, "point_id", str(point.point_id))
        tables.append(table.dropna())
    return pd.concat(tables, ignore_index=True)
