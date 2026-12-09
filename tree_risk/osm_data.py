"""Download the Geofabrik extract (recording its date) and read OSM layers from it."""

import json
import re
from datetime import UTC, datetime

import config as C
import geopandas as gpd
import pandas as pd
import requests


def download_pbf(force: bool = False) -> dict:
    """Download the PBF once and save where/when it came from. Returns that record."""
    C.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if C.PBF_PATH.exists() and C.DOWNLOAD_INFO_PATH.exists() and not force:
        info = json.loads(C.DOWNLOAD_INFO_PATH.read_text())
        print(
            f"Using cached {C.PBF_PATH.name} (snapshot {info['snapshot_date']}, "
            f"downloaded {info['downloaded_utc']})"
        )
        return info

    print(f"Downloading {C.GEOFABRIK_PBF_URL} ...")
    with requests.get(C.GEOFABRIK_PBF_URL, stream=True, timeout=300) as resp:
        resp.raise_for_status()
        tmp = C.PBF_PATH.with_suffix(".part")
        with open(tmp, "wb") as f:
            f.writelines(resp.iter_content(chunk_size=1 << 20))
        tmp.replace(C.PBF_PATH)
        # "latest" redirects to a dated file, e.g. lithuania-261207.osm.pbf = data of 2026-12-07
        m = re.search(r"-(\d{6})\.osm\.pbf", resp.url)
        snapshot = (
            datetime.strptime(m.group(1), "%y%m%d").date().isoformat() if m else None
        )
        info = {
            "source": "OpenStreetMap contributors, extract by Geofabrik GmbH (ODbL 1.0)",
            "requested_url": C.GEOFABRIK_PBF_URL,
            "resolved_url": resp.url,
            "snapshot_date": snapshot,
            "last_modified": resp.headers.get("Last-Modified"),
            "downloaded_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "bytes": C.PBF_PATH.stat().st_size,
        }
    C.DOWNLOAD_INFO_PATH.write_text(json.dumps(info, indent=2))
    print(f"Saved {C.PBF_PATH.name}: snapshot {snapshot}")
    return info


def _tag(other_tags, key):
    """Pull one key out of GDAL's hstore-style other_tags string."""
    if not isinstance(other_tags, str):
        return None
    m = re.search(rf'"{re.escape(key)}"=>"((?:[^"\\]|\\.)*)"', other_tags)
    return m.group(1) if m else None


def _read(layer, where, bbox=None, columns=None):
    return gpd.read_file(
        C.PBF_PATH,
        layer=layer,
        where=where,
        bbox=bbox,
        columns=columns,
        engine="pyogrio",
    )


def read_running_lines() -> gpd.GeoDataFrame:
    """All railway=rail ways with their service/usage tags.

    The router penalises service=yard/siding/spur/crossover tracks heavily, so the
    route cannot cut through station yards. railway=construction is not read: in
    Lithuania it is Rail Baltica (a different, 1435 mm line).
    """
    rail = _read(
        "lines", "railway = 'rail'", columns=["osm_id", "name", "railway", "other_tags"]
    )
    for key in ("service", "usage", "gauge", "electrified"):
        rail[key] = rail["other_tags"].map(lambda s, k=key: _tag(s, k))
    print(
        f"Railway lines: {len(rail)} railway=rail ways, "
        f"{rail['service'].isna().sum()} running lines (no service=* tag)"
    )
    return rail.drop(columns="other_tags").to_crs(C.CALC_CRS)


def read_forest(bbox_wgs84) -> gpd.GeoDataFrame:
    """landuse=forest and natural=wood polygons inside a WGS84 bbox."""
    forest = _read(
        "multipolygons",
        C.FOREST_FILTER,
        bbox=bbox_wgs84,
        columns=["osm_id", "osm_way_id", "landuse", "natural"],
    )
    forest["forest_tag"] = (
        forest["landuse"]
        .eq("forest")
        .map({True: "landuse=forest", False: "natural=wood"})
    )
    return forest.to_crs(C.CALC_CRS)


def read_assets(bbox_wgs84) -> gpd.GeoDataFrame:
    """Level crossings (points) and traction substations (points or areas)."""
    crossing_where = (
        'other_tags LIKE \'%"railway"=>"level_crossing"%\' OR '
        'other_tags LIKE \'%"railway"=>"crossing"%\''
    )
    sub_where = 'other_tags LIKE \'%"power"=>"substation"%\''

    pts = _read(
        "points",
        f"({crossing_where}) OR ({sub_where})",
        bbox=bbox_wgs84,
        columns=["osm_id", "name", "other_tags"],
    )
    pts["osm_type"] = "node"
    areas = _read(
        "multipolygons",
        sub_where,
        bbox=bbox_wgs84,
        columns=["osm_id", "osm_way_id", "name", "other_tags"],
    )
    areas["osm_type"] = (
        areas["osm_way_id"].notna().map({True: "way", False: "relation"})
    )
    areas["osm_id"] = areas["osm_id"].fillna(areas["osm_way_id"])
    areas = areas.drop(columns="osm_way_id")
    areas["geometry"] = (
        areas.to_crs(C.CALC_CRS).representative_point().to_crs(areas.crs)
    )

    a = pd.concat([pts, areas], ignore_index=True)
    a["railway"] = a["other_tags"].map(lambda s: _tag(s, "railway"))
    a["power"] = a["other_tags"].map(lambda s: _tag(s, "power"))
    a["substation"] = a["other_tags"].map(lambda s: _tag(s, "substation"))
    a["operator"] = a["other_tags"].map(lambda s: _tag(s, "operator"))
    a["voltage"] = a["other_tags"].map(lambda s: _tag(s, "voltage"))

    is_traction = a["power"].eq("substation") & (
        a["substation"].eq("traction")
        | a["name"].fillna("").str.contains(C.TRACTION_NAME_PATTERN, case=False)
        | a["operator"].fillna("").str.contains(C.TRACTION_OPERATOR_PATTERN, case=False)
    )
    a["asset_type"] = None
    a.loc[a["railway"].eq("level_crossing"), "asset_type"] = "level_crossing"
    a.loc[a["railway"].eq("crossing"), "asset_type"] = "pedestrian_crossing"
    a.loc[is_traction, "asset_type"] = "traction_substation"
    a = a[a["asset_type"].notna()].drop(columns=["other_tags", "railway", "power"])
    return gpd.GeoDataFrame(a, geometry="geometry", crs=C.EXPORT_CRS).to_crs(C.CALC_CRS)


def read_places(bbox_wgs84) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Named railway stations/halts and settlements (place=city..hamlet) as points."""
    rail_where = (
        'other_tags LIKE \'%"railway"=>"station"%\' OR '
        'other_tags LIKE \'%"railway"=>"halt"%\''
    )
    stations = _read(
        "points", rail_where, bbox=bbox_wgs84, columns=["osm_id", "name", "other_tags"]
    )
    stations["railway"] = stations["other_tags"].map(lambda s: _tag(s, "railway"))
    stations = stations[
        stations["railway"].isin(["station", "halt"]) & stations["name"].notna()
    ]

    classes = ", ".join(f"'{c}'" for c in C.SETTLEMENT_CLASSES)
    settlements = _read(
        "points",
        f"place IN ({classes})",
        bbox=bbox_wgs84,
        columns=["osm_id", "name", "place"],
    )
    settlements = settlements[settlements["name"].notna()]
    return (
        stations[["name", "railway", "geometry"]].to_crs(C.CALC_CRS),
        settlements[["name", "place", "geometry"]].to_crs(C.CALC_CRS),
    )
