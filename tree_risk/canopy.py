"""Final phase: can a tree actually reach the overhead line?

Canopy heights come from the Meta / WRI 1 m global canopy height map
(Tolan et al. 2024, CC BY 4.0). For every 1 km segment the canopy around the
track is resampled onto a 1 m EPSG:3346 grid (max height per cell, so tall
crowns are not averaged away) and cached under data/canopy_cache/.

A tree of height h standing d metres from the track can fall onto it if
h >= d (+ REACH_MARGIN_M). It can then hit every point of the track within a
radius h of its base: on a locally straight track that is a stretch of
2 * sqrt(h^2 - d^2) centred on the tree ("track" layer). To reach the contact
wire, z = CONTACT_WIRE_HEIGHT_M above the rails, it needs h >= sqrt(d^2 + z^2)
and hits 2 * sqrt(h^2 - d^2 - z^2) of it ("wire" layer, the headline).

Each segment is analysed once; the candidate cells (position, height, distance)
are kept, so both layers and the sensitivity grid are cheap filters on them.
"""

import json
import math
import time
from concurrent.futures import ThreadPoolExecutor

import config as C
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import Window, from_bounds
from scipy.ndimage import distance_transform_edt
from shapely.geometry import LineString, box
from shapely.ops import substring
from zones import merge_intervals, overlap

GDAL_ENV = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_CHUNK_SIZE": 2
    * 1024
    * 1024,  # tiles are 1-row strips: fetch big chunks
    "GDAL_HTTP_MULTIRANGE": "YES",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "GDAL_HTTP_MAX_RETRY": 5,
    "GDAL_HTTP_RETRY_DELAY": 2,
}


def load_tile_index() -> gpd.GeoDataFrame:
    path = C.DATA_DIR / "canopy_tiles.geojson"
    if not path.exists():
        resp = requests.get(C.CANOPY_TILES_URL, timeout=120)
        resp.raise_for_status()
        path.write_bytes(resp.content)
    return gpd.read_file(path)


def _grid(geom):
    """1 m EPSG:3346 grid covering geom buffered by CANOPY_SEARCH_M."""
    r = C.CANOPY_RES_M
    x0, y0, x1, y1 = geom.buffer(C.CANOPY_SEARCH_M).bounds
    x0, y0 = math.floor(x0 / r) * r, math.floor(y0 / r) * r
    x1, y1 = math.ceil(x1 / r) * r, math.ceil(y1 / r) * r
    shape = (round((y1 - y0) / r), round((x1 - x0) / r))
    return (x0, y0, x1, y1), shape, from_origin(x0, y1, r, r)


def fetch_chm(bounds, shape, transform, tiles: gpd.GeoDataFrame) -> np.ndarray:
    """Canopy height (m, uint8) on the given grid, from cache or the remote tiles."""
    C.CANOPY_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = "chm_{:.0f}_{:.0f}_{:.0f}_{:.0f}_{:g}.npz".format(*bounds, C.CANOPY_RES_M)
    cache = C.CANOPY_CACHE_DIR / key
    if cache.exists():
        return np.load(cache)["chm"]

    out = np.zeros(shape, dtype=np.uint8)
    wgs = transform_bounds(C.CALC_CRS, "EPSG:4326", *bounds, densify_pts=21)
    hits = tiles[tiles.intersects(box(*wgs))]
    with rasterio.Env(**GDAL_ENV):
        for tile in hits["tile"]:
            with rasterio.open(C.CANOPY_TILE_URL.format(tile=tile)) as src:
                mb = transform_bounds(C.CALC_CRS, src.crs, *bounds, densify_pts=21)
                win = (
                    from_bounds(*mb, transform=src.transform)
                    .round_offsets()
                    .round_lengths()
                )
                (r0, r1), (c0, c1) = win.toranges()
                win = Window.from_slices(  # pad 2 px, clip to the tile
                    (max(r0 - 2, 0), min(r1 + 2, src.height)),
                    (max(c0 - 2, 0), min(c1 + 2, src.width)),
                )
                arr = src.read(1, window=win)
                tmp = np.zeros(shape, dtype=np.uint8)
                reproject(
                    arr,
                    tmp,
                    src_transform=src.window_transform(win),
                    src_crs=src.crs,
                    dst_transform=transform,
                    dst_crs=C.CALC_CRS,
                    resampling=Resampling.max,
                    src_nodata=None,
                    dst_nodata=0,
                )
                np.maximum(out, tmp, out=out)
    np.savez_compressed(cache, chm=out)
    return out


def _cutoffs() -> tuple[float, float]:
    """Loosest distance / height cut-offs over the main run and the sensitivity grid."""
    return (
        min(C.MIN_TREE_DIST_M, *C.SENSITIVITY_MIN_DIST_M),
        min(C.MIN_TREE_HEIGHT_M, *C.SENSITIVITY_MIN_HEIGHT_M),
    )


def analyse_segment(i, route, tiles):
    """Canopy cells near segment i that could reach the track under the loosest cut-offs.

    Returns (max_tree_height_m, m, h, d): for each cell its position along the route
    (metres from Vilnius), height and horizontal distance to the track centreline.
    Cells near a segment boundary appear in both neighbours; unions make that harmless.
    """
    L = route.length
    a, b = i * C.SEGMENT_LENGTH_M, min((i + 1) * C.SEGMENT_LENGTH_M, L)
    ea, eb = max(0.0, a - C.CANOPY_SEARCH_M), min(L, b + C.CANOPY_SEARCH_M)
    seg, ext = substring(route, a, b), substring(route, ea, eb)
    if not isinstance(ext, LineString):
        raise TypeError(f"segment {i}: degenerate route piece {ext.geom_type}")

    bounds, shape, transform = _grid(ext)
    H = fetch_chm(bounds, shape, transform, tiles).astype(np.float32)

    # Distance of every cell to the segment (for max height) and to the extended line.
    def dist_grid(line):
        mask = rasterize(
            [(line, 1)],
            out_shape=shape,
            transform=transform,
            all_touched=True,
            dtype=np.uint8,
        )
        return distance_transform_edt(mask == 0) * C.CANOPY_RES_M

    d_seg = dist_grid(seg)
    near_seg = d_seg <= C.CANOPY_SEARCH_M
    max_h = float(H[near_seg].max()) if near_seg.any() else 0.0

    # Pre-filter on the raster distance, then use exact distances for the survivors.
    min_d, min_h = _cutoffs()
    d_ext = dist_grid(ext)
    rows, cols = np.nonzero(
        (H >= min_h) & (H + 1.5 * C.CANOPY_RES_M >= d_ext + C.REACH_MARGIN_M)
    )
    empty = np.empty(0)
    if len(rows) == 0:
        return max_h, empty, empty, empty
    x0, _, _, y1 = bounds
    pts = shapely.points(
        x0 + (cols + 0.5) * C.CANOPY_RES_M, y1 - (rows + 0.5) * C.CANOPY_RES_M
    )
    h = H[rows, cols].astype(float)
    d = shapely.distance(pts, ext)
    ok = (h >= d + C.REACH_MARGIN_M) & (d >= min_d)
    m = np.asarray(shapely.line_locate_point(ext, pts[ok])) + ea
    return max_h, m, h[ok], d[ok]


def tree_cells(route, n_segments: int):
    """Run all segments. Returns per-segment max heights and the candidate cells (m, h, d)."""
    tiles = load_tile_index()
    t0 = time.time()
    results = []

    def work(i):
        for _ in range(2):  # retry flaky tile reads, then let the third attempt raise
            try:
                return analyse_segment(i, route, tiles)
            except rasterio.errors.RasterioIOError:
                time.sleep(5)
        return analyse_segment(i, route, tiles)

    with ThreadPoolExecutor(max_workers=C.CANOPY_WORKERS) as pool:
        for res in pool.map(work, range(n_segments)):  # yields in segment order
            results.append(res)
            done = len(results)
            if done % 25 == 0 or done == n_segments:
                print(
                    f"  canopy: {done}/{n_segments} segments ({time.time() - t0:.0f} s)"
                )

    max_h = np.array([r[0] for r in results])
    m, h, d = (np.concatenate([r[k] for r in results]) for k in (1, 2, 3))
    return max_h, m, h, d


def reach_stretches(
    m, h, d, route_len_m, *, layer, min_dist=None, min_height=None
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Stretches of track a falling tree can reach.

    layer "track": reaches if h >= d' (d' = d + REACH_MARGIN_M), over 2*sqrt(h^2 - d'^2).
    layer "wire":  reaches the contact wire z m above the rails if h >= sqrt(d'^2 + z^2),
                   over 2*sqrt(h^2 - d'^2 - z^2).
    Returns (stretches (n, 2) in metres along the route, tallest tree, closest tree).
    """
    min_dist = C.MIN_TREE_DIST_M if min_dist is None else min_dist
    min_height = C.MIN_TREE_HEIGHT_M if min_height is None else min_height
    z = {"track": 0.0, "wire": C.CONTACT_WIRE_HEIGHT_M}[layer]
    dd = d + C.REACH_MARGIN_M
    slack = h**2 - dd**2 - z**2
    keep = (h >= min_height) & (d >= min_dist) & (slack >= 0)
    half = np.sqrt(slack[keep])
    iv = np.column_stack(
        [
            np.clip(m[keep] - half, 0, route_len_m),
            np.clip(m[keep] + half, 0, route_len_m),
        ]
    )
    merged, order, group = merge_intervals(iv, return_groups=True)
    hk, dk = h[keep][order], d[keep][order]
    tallest = np.zeros(len(merged))
    closest = np.full(len(merged), np.inf)
    np.maximum.at(tallest, group, hk)
    np.minimum.at(closest, group, dk)
    return merged, tallest, closest


def per_segment_reach(segments: gpd.GeoDataFrame, reach: np.ndarray) -> np.ndarray:
    return np.array(
        [
            overlap(reach, a * 1000, b * 1000)
            for a, b in zip(segments["km_start"], segments["km_end"], strict=True)
        ]
    )


def add_segment_fields(segments: gpd.GeoDataFrame, max_h, reach_track, reach_wire):
    seg = segments.copy()
    seg["max_tree_height_m"] = np.round(max_h, 1)
    seg["reach_m"] = np.round(per_segment_reach(seg, reach_track), 2)
    seg["tree_can_reach"] = seg["reach_m"] > 0
    seg["reach_wire_m"] = np.round(per_segment_reach(seg, reach_wire), 2)
    seg["tree_can_reach_wire"] = seg["reach_wire_m"] > 0
    return seg


def sensitivity(segments, m, h, d, route_len_m) -> pd.DataFrame:
    """ "Can reach" for every combination of the sensitivity cut-offs, both layers."""
    rows = []
    for min_dist in C.SENSITIVITY_MIN_DIST_M:
        for min_height in C.SENSITIVITY_MIN_HEIGHT_M:
            for layer in ("wire", "track"):
                reach, _, _ = reach_stretches(
                    m,
                    h,
                    d,
                    route_len_m,
                    layer=layer,
                    min_dist=min_dist,
                    min_height=min_height,
                )
                per_seg = per_segment_reach(segments, reach)
                total = per_seg.sum()
                top = np.argsort(-per_seg, kind="stable")[:5]
                rows.append(
                    {
                        "min_dist_m": min_dist,
                        "min_height_m": min_height,
                        "layer": layer,
                        "reach_km": round(total / 1000, 2),
                        "reach_pct": round(100 * total / route_len_m, 2),
                        "n_segments": int((per_seg > 0).sum()),
                        "top5_segment_ids": ";".join(
                            segments["segment_id"].iloc[top[per_seg[top] > 0]]
                        ),
                    }
                )
    return pd.DataFrame(rows)


def headline_range(sens: pd.DataFrame, layer: str) -> str:
    """'X–Y km (Z–W %)' over the sensitivity grid."""
    s = sens[sens["layer"] == layer]
    return (
        f"{s['reach_km'].min():.2f}–{s['reach_km'].max():.2f} km "
        f"({s['reach_pct'].min():.2f}–{s['reach_pct'].max():.2f} %)"
    )


def write_dataset_note(path):
    path.write_text(
        json.dumps(
            {
                "dataset": "Meta / WRI High Resolution Canopy Height Maps (global, v1)",
                "citation": "Tolan et al. (2024), Remote Sensing of Environment 300, 113888",
                "licence": "CC BY 4.0",
                "url": C.CANOPY_TILE_URL.format(tile="{quadkey}"),
                "resolution": "~1 m nominal (1.19 m EPSG:3857 pixel = ~0.67 m on the ground at 55-56 N), "
                f"resampled to {C.CANOPY_RES_M:g} m EPSG:3346 with max",
                "imagery_years": "Maxar imagery, mostly 2009-2020 (varies by tile)",
            },
            indent=2,
        )
    )
