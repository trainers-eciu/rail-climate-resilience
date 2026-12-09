"""Forest-distance zones, 1 km segments, hotspots and the summary table.

Everything is measured along the route ("measure" = metres from the Vilnius end),
so a stretch of track is just an interval [start, end] on that axis.
"""

import math

import config as C
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import LineString
from shapely.ops import substring

ZONE_LABELS = {
    1: f"Zone 1: within {C.ZONE1_M:g} m of forest",
    2: f"Zone 2: {C.ZONE1_M:g}-{C.ZONE2_M:g} m from forest",
    3: f"Zone 3: outside the {C.ZONE2_M:g} m buffer",
}


# ---------------------------------------------------------------- interval helpers
def to_intervals(geom, route: LineString) -> np.ndarray:
    """Pieces of the route (result of an overlay) -> sorted (n, 2) measure intervals."""
    parts = [
        g for g in getattr(geom, "geoms", [geom]) if not g.is_empty and g.length > 0
    ]
    if not parts:
        return np.empty((0, 2))
    starts = shapely.line_locate_point(route, shapely.get_point(parts, 0))
    ends = shapely.line_locate_point(route, shapely.get_point(parts, -1))
    iv = np.sort(np.column_stack([starts, ends]), axis=1)
    return merge_intervals(iv)


def merge_intervals(iv: np.ndarray, gap: float = 1e-6, return_groups: bool = False):
    """Union of intervals (touching or overlapping ones are joined).

    With return_groups, also returns the sort order and, for each sorted input
    interval, the index of the merged interval it ended up in.
    """
    if len(iv) == 0:
        empty = np.empty((0, 2))
        return (empty, np.array([], int), np.array([], int)) if return_groups else empty
    order = np.argsort(iv[:, 0], kind="stable")
    iv = iv[order]
    reach = np.maximum.accumulate(iv[:, 1])
    new = np.r_[True, iv[1:, 0] > reach[:-1] + gap]
    first = np.flatnonzero(new)
    merged = np.column_stack([iv[first, 0], np.maximum.reduceat(iv[:, 1], first)])
    if return_groups:
        return merged, order, np.cumsum(new) - 1
    return merged


def overlap(iv: np.ndarray, a: float, b: float) -> float:
    """Total length of the intervals inside [a, b]."""
    if len(iv) == 0:
        return 0.0
    return float(
        np.clip(np.minimum(iv[:, 1], b) - np.maximum(iv[:, 0], a), 0, None).sum()
    )


# ---------------------------------------------------------------- forest + zones
def prepare_forest(forest: gpd.GeoDataFrame, route: LineString) -> gpd.GeoDataFrame:
    """Valid forest polygons within FOREST_SEARCH_M of the route."""
    forest = forest[forest.geometry.notna()].copy()
    forest["geometry"] = forest.geometry.make_valid()
    forest = forest[
        forest.geometry.geom_type.isin(
            ["Polygon", "MultiPolygon", "GeometryCollection"]
        )
    ]
    idx = forest.sindex.query(route.buffer(C.FOREST_SEARCH_M), predicate="intersects")
    forest = forest.iloc[np.sort(idx)].reset_index(drop=True)
    print(
        f"Forest polygons within {C.FOREST_SEARCH_M:.0f} m: {len(forest)} "
        f"({forest['forest_tag'].value_counts().to_dict()})"
    )
    return forest


def zone_intervals(route: LineString, forest: gpd.GeoDataFrame) -> dict:
    """Zone 1/2/3 as measure intervals. They tile [0, route length] exactly."""
    near = forest.iloc[
        forest.sindex.query(route.buffer(C.ZONE2_M + 1), predicate="intersects")
    ]
    buf1 = shapely.union_all(near.geometry.buffer(C.ZONE1_M).values)
    buf2 = shapely.union_all(near.geometry.buffer(C.ZONE2_M).values)
    z1 = to_intervals(route.intersection(buf1), route)
    z12 = to_intervals(route.intersection(buf2), route)
    z3 = to_intervals(route.difference(buf2), route)
    # Zone 2 = (within 10 m) minus (within 6 m), done on intervals to avoid slivers
    z2 = subtract_intervals(z12, z1)
    return {1: z1, 2: z2, 3: z3}


def subtract_intervals(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    out = []
    for s, e in a:
        cur = s
        for bs, be in b[(b[:, 1] > s) & (b[:, 0] < e)] if len(b) else []:
            if bs > cur:
                out.append([cur, bs])
            cur = max(cur, be)
        if cur < e:
            out.append([cur, e])
    return np.array(out) if out else np.empty((0, 2))


# ---------------------------------------------------------------- segments
def nearest_hub(km: float, hubs: gpd.GeoDataFrame) -> str:
    """Nearest hub station measured along the track."""
    return hubs["station"].iat[int(np.argmin(np.abs(hubs["km"].to_numpy() - km)))]


def build_segments(route: LineString, hubs, forest, zones) -> gpd.GeoDataFrame:
    L = route.length
    n = math.ceil(L / C.SEGMENT_LENGTH_M)
    rows = []
    for i in range(n):
        a, b = i * C.SEGMENT_LENGTH_M, min((i + 1) * C.SEGMENT_LENGTH_M, L)
        geom = substring(route, a, b)
        z = {k: overlap(zones[k], a, b) for k in (1, 2, 3)}
        worst = 1 if z[1] > 0 else 2 if z[2] > 0 else 3
        idx = forest.sindex.query(geom, predicate="dwithin", distance=C.FOREST_SEARCH_M)
        dmin = (
            float(forest.geometry.iloc[idx].distance(geom).min())
            if len(idx)
            else C.FOREST_SEARCH_M
        )
        rows.append(
            {
                "segment_id": C.segment_id(i),
                "km_start": round(a / 1000.0, 3),
                "km_end": round(b / 1000.0, 3),
                "length_m": round(b - a, 2),
                "zone1_m": round(z[1], 2),
                "zone2_m": round(z[2], 2),
                "zone3_m": round(z[3], 2),
                "worst_zone": worst,
                "min_forest_dist_m": round(min(dmin, C.FOREST_SEARCH_M), 2),
                "nearest_station": nearest_hub((a + b) / 2000.0, hubs),
                "geometry": geom,
            }
        )
    return gpd.GeoDataFrame(rows, crs=C.CALC_CRS)


# ---------------------------------------------------------------- hotspots
def stretches_table(
    route, hubs, iv: np.ndarray, extra: dict | None = None
) -> pd.DataFrame:
    """One row per stretch: location, length, segment of its midpoint."""
    if len(iv) == 0:
        return pd.DataFrame()
    mid = iv.mean(axis=1)
    pts = gpd.GeoSeries(
        shapely.line_interpolate_point(route, mid), crs=C.CALC_CRS
    ).to_crs(C.EXPORT_CRS)
    df = pd.DataFrame(
        {
            "segment_id": [C.segment_id(int(m // C.SEGMENT_LENGTH_M)) for m in mid],
            "km_start": np.round(iv[:, 0] / 1000.0, 3),
            "km_end": np.round(iv[:, 1] / 1000.0, 3),
            "length_m": np.round(iv[:, 1] - iv[:, 0], 1),
            "lat": np.round(pts.y.to_numpy(), 6),
            "lon": np.round(pts.x.to_numpy(), 6),
            "nearest_station": [nearest_hub(m / 1000.0, hubs) for m in mid],
        }
    )
    for k, v in (extra or {}).items():
        df[k] = v
    return df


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
    "location",
    "reason",
]


def forest_hotspots(route, hubs, zones) -> pd.DataFrame:
    """Longest Zone 1 stretches, then the longest Zone 2 stretches (no `location` yet)."""
    parts = []
    for zone, top in ((1, C.HOTSPOTS_ZONE1), (2, C.HOTSPOTS_ZONE2)):
        t = stretches_table(route, hubs, zones[zone])
        if t.empty:
            continue
        t.insert(3, "zone", zone)
        t["reason"] = f"zone{zone}"
        parts.append(t.sort_values("length_m", ascending=False).head(top))
    hs = pd.concat(parts, ignore_index=True)
    hs.insert(0, "rank", range(1, len(hs) + 1))
    return hs


def worst_zone(zones, start_m: float, end_m: float) -> int:
    """Worst OSM forest zone touched by a stretch."""
    if overlap(zones[1], start_m, end_m) > 0:
        return 1
    return 2 if overlap(zones[2], start_m, end_m) > 0 else 3


# ---------------------------------------------------------------- summary
def summary_table(
    route_len_m: float, zones: dict, reach_layers: dict | None = None
) -> pd.DataFrame:
    """km and % per zone, plus one row per "can reach" layer (label -> stretches)."""
    rows = [{"category": "Total route", "km": route_len_m / 1000.0, "pct": 100.0}]
    layers = {ZONE_LABELS[k]: zones[k] for k in (1, 2, 3)} | (reach_layers or {})
    for label, iv in layers.items():
        km = overlap(iv, 0, route_len_m) / 1000.0
        rows.append(
            {"category": label, "km": km, "pct": 100.0 * km * 1000 / route_len_m}
        )
    df = pd.DataFrame(rows)
    df["km"] = df["km"].round(2)
    df["pct"] = df["pct"].round(2)
    return df


def check_zones(route_len_m: float, zones: dict, segments: gpd.GeoDataFrame) -> None:
    total = sum(overlap(zones[k], 0, route_len_m) for k in (1, 2, 3))
    seg_total = segments[["zone1_m", "zone2_m", "zone3_m"]].to_numpy().sum()
    print(
        f"Zone lengths sum to {total:.2f} m; route is {route_len_m:.2f} m "
        f"(difference {total - route_len_m:+.3f} m). Segment zone sum: {seg_total:.2f} m."
    )
    bad = (
        segments[["zone1_m", "zone2_m", "zone3_m"]].sum(axis=1) - segments["length_m"]
    ).abs() > 0.05
    if bad.any():
        print(
            f"WARNING: {bad.sum()} segments whose zone metres do not add up to their length"
        )
    if abs(total - route_len_m) > 1.0:
        print("WARNING: zones do not add up to the route length")
