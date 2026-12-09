"""Build the tree-fall risk layer for the Vilnius-Klaipėda mainline.

python run.py            # draft + final (canopy height, assets)
python run.py --draft    # forest-distance method only (no canopy download)
"""

import argparse
import json
import shutil
import warnings

import config as C
import geopandas as gpd
import maps
import numpy as np
import osm_data
import pandas as pd
import route as route_mod
import zones as Z

warnings.filterwarnings("ignore", message=".*Geometry is in a geographic CRS.*")


def build_assets(route, hubs, bbox):
    a = osm_data.read_assets(bbox)
    a["dist_to_track_m"] = a.distance(route).round(1)
    keep = (
        a["asset_type"].str.endswith("crossing")
        & (a["dist_to_track_m"] <= C.ASSET_CROSSING_MAX_M)
    ) | (
        (a["asset_type"] == "traction_substation")
        & (a["dist_to_track_m"] <= C.ASSET_SUBSTATION_MAX_M)
    )
    a = a[keep].copy()
    m = a.geometry.apply(route.project)
    a["km"] = (m / 1000).round(3)
    a["segment_id"] = [
        C.segment_id(int(min(v, route.length - 1e-6) // C.SEGMENT_LENGTH_M)) for v in m
    ]
    a["nearest_station"] = [Z.nearest_hub(v / 1000, hubs) for v in m]
    a["osm_id"] = a["osm_type"] + "/" + a["osm_id"].astype(str)
    a = a.sort_values("km")
    cols = [
        "asset_type",
        "osm_id",
        "name",
        "segment_id",
        "km",
        "dist_to_track_m",
        "nearest_station",
        "operator",
        "voltage",
        "substation",
        "geometry",
    ]
    print("Assets:", a["asset_type"].value_counts().to_dict())
    return a[cols].reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--draft", action="store_true", help="skip canopy height and assets"
    )
    ap.add_argument(
        "--redownload", action="store_true", help="fetch a fresh Geofabrik extract"
    )
    args = ap.parse_args()
    out = C.OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)

    # 1. Data + route ---------------------------------------------------------
    info = osm_data.download_pbf(force=args.redownload)
    rail = osm_data.read_running_lines()
    route, hubs, legs = route_mod.build_route(rail)
    route_mod.check_route(route, hubs, legs)
    L = route.length
    maps.junction_checks(out / "routing_junction_check.png", route, hubs, rail)

    # 2. Forest zones + segments ---------------------------------------------
    bbox = tuple(
        gpd.GeoSeries([route.buffer(C.ASSET_SUBSTATION_MAX_M)], crs=C.CALC_CRS)
        .to_crs(C.EXPORT_CRS)
        .total_bounds
    )
    forest = Z.prepare_forest(osm_data.read_forest(bbox), route)
    zones = Z.zone_intervals(route, forest)
    segments = Z.build_segments(route, hubs, forest, zones)
    Z.check_zones(L, zones, segments)
    hotspots = Z.forest_hotspots(route, hubs, zones)

    # 3. Final phase: canopy height + assets ---------------------------------
    reach = reach_hotspots = assets = None
    if not args.draft:
        print(
            "Canopy height (Meta/WRI 1 m) along the line; first run downloads ~2-3 GB of tile strips..."
        )
        import canopy

        max_h, reach, reach_h, reach_d = canopy.tree_reach(route, len(segments))
        segments = canopy.add_segment_fields(segments, max_h, reach)
        worst = [
            1
            if Z.overlap(zones[1], s, e) > 0
            else 2
            if Z.overlap(zones[2], s, e) > 0
            else 3
            for s, e in reach
        ]
        t = Z.stretches_table(
            route,
            hubs,
            reach,
            extra={
                "zone": worst,
                "max_tree_height_m": np.round(reach_h, 1),
                "min_tree_dist_m": np.round(reach_d, 1),
            },
        )
        reach_hotspots = (
            t.sort_values("length_m", ascending=False)
            .head(C.HOTSPOTS_ZONE1)
            .reset_index(drop=True)
        )
        reach_hotspots.insert(0, "rank", range(1, len(reach_hotspots) + 1))
        reach_hotspots = reach_hotspots[
            [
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
            ]
        ]
        canopy.write_dataset_note(out / "canopy_dataset.json")
        assets = build_assets(route, hubs, bbox)
        assets.to_crs(C.EXPORT_CRS).to_file(out / "assets.geojson", driver="GeoJSON")

    # 4. Write shared files ---------------------------------------------------
    segments.to_crs(C.EXPORT_CRS).to_file(out / "segments.geojson", driver="GeoJSON")
    if reach_hotspots is not None:
        reach_hotspots.to_csv(out / "hotspots.csv", index=False)
        hotspots.to_csv(out / "hotspots_forest_distance.csv", index=False)
    else:
        hotspots.to_csv(out / "hotspots.csv", index=False)
    summary = Z.summary_table(L, zones, reach)
    summary.to_csv(out / "summary.csv", index=False)
    legs.to_csv(out / "route_legs.csv", index=False, float_format="%.3f")
    gpd.GeoDataFrame(
        hubs.drop(columns="geometry").round(3), geometry=hubs.geometry, crs=C.CALC_CRS
    ).to_crs(C.EXPORT_CRS).to_file(out / "hubs.geojson", driver="GeoJSON")
    shutil.copy(C.DOWNLOAD_INFO_PATH, out / "osm_download_info.json")
    (out / "run_info.json").write_text(
        json.dumps(
            {
                "phase": "draft" if args.draft else "final",
                "route_length_km": round(L / 1000, 3),
                "segments": len(segments),
                "osm_snapshot_date": info["snapshot_date"],
                "osm_downloaded_utc": info["downloaded_utc"],
                "zone1_m": C.ZONE1_M,
                "zone2_m": C.ZONE2_M,
                "reach_margin_m": None if args.draft else C.REACH_MARGIN_M,
            },
            indent=2,
            ensure_ascii=False,
        )
    )

    # 5. Maps -----------------------------------------------------------------
    if reach_hotspots is not None and len(reach_hotspots):
        top = reach_hotspots.iloc[0]
    else:
        top = hotspots.iloc[0]
    p = route.interpolate((top["km_start"] + top["km_end"]) * 500)
    top_info = {
        "x": p.x,
        "y": p.y,
        "label": f"{top['segment_id']}, km {top['km_start']:.1f}",
    }
    maps.static_map(
        out / "corridor_forest_risk_map.png",
        route,
        hubs,
        zones,
        forest,
        top_info,
        reach=reach,
        data_date=info["snapshot_date"],
    )
    maps.web_map(
        out / "corridor_risk_map.html",
        route,
        hubs,
        zones,
        forest,
        segments,
        hotspots,
        reach_hotspots=reach_hotspots,
        reach=reach,
        assets=assets,
    )

    # 6. Print the slide numbers ----------------------------------------------
    pd.set_option("display.width", 160)
    print(
        f"\n=== Tree-fall screening summary (OSM snapshot {info['snapshot_date']}) ==="
    )
    print(summary.to_string(index=False))
    print("\nTop hotspots:")
    print(
        (reach_hotspots if reach_hotspots is not None else hotspots)
        .head(10)
        .to_string(index=False)
    )
    print(f"\nOutputs written to {out}")


if __name__ == "__main__":
    main()
