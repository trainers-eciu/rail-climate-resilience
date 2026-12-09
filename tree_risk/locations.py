"""Human-readable place names for stretches: "between A and B, near C"."""

import config as C
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import LineString


def route_stations(stations: gpd.GeoDataFrame, route: LineString) -> pd.DataFrame:
    """Stations/halts on the route, ordered by km. One row per name (closest node wins)."""
    st = stations.copy()
    st["dist_m"] = shapely.distance(st.geometry.values, route)
    st = st[st["dist_m"] <= C.STATION_MAX_DIST_M]
    st = st.sort_values("dist_m").drop_duplicates("name")
    st["km"] = shapely.line_locate_point(route, st.geometry.values) / 1000.0
    return st.sort_values("km")[["name", "km"]].reset_index(drop=True)


def describe(
    km: float, point, stations: pd.DataFrame, settlements: gpd.GeoDataFrame
) -> str:
    """Place description for a point on the route at `km`.

    `stations` has name and km (sorted); `settlements` are points in the same CRS.
    """
    kms = stations["km"].to_numpy()
    i = int(np.searchsorted(kms, km, side="right"))
    before = stations["name"].iat[i - 1] if i > 0 else None
    after = stations["name"].iat[i] if i < len(stations) else None
    if before and after and before != after:
        text = f"between {before} and {after}"
    else:
        text = f"near {before or after}" if (before or after) else ""

    if len(settlements):
        nearest = settlements["name"].iat[
            int(np.argmin(shapely.distance(settlements.geometry.values, point)))
        ]
        if nearest not in (before, after):
            text = f"{text}, near {nearest}" if text else f"near {nearest}"
    return text


def add_locations(
    table: pd.DataFrame, route: LineString, stations: pd.DataFrame, settlements
) -> pd.DataFrame:
    """Add a `location` column to a stretches table (uses km_start/km_end)."""
    out = table.copy()
    mid_km = (out["km_start"] + out["km_end"]) / 2
    points = shapely.line_interpolate_point(route, mid_km.to_numpy() * 1000)
    out["location"] = [
        describe(k, p, stations, settlements)
        for k, p in zip(mid_km, points, strict=True)
    ]
    return out
