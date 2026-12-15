"""Build the tree-fall risk layer for the Vilnius-Klaipėda mainline.

python run.py            # draft + final (canopy height, assets)
python run.py --draft    # forest-distance method only (no canopy download)
"""

import argparse
import json
import shutil
import warnings

import canopy
import config as C
import geopandas as gpd
import locations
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
    stations, settlements = osm_data.read_places(bbox)
    route_stations = locations.route_stations(stations, route)
    print(
        f"Stations/halts on the route: {len(route_stations)}; settlements: {len(settlements)}"
    )

    def finish_hotspots(t):
        return locations.add_locations(t, route, route_stations, settlements)

    hotspots = finish_hotspots(Z.forest_hotspots(route, hubs, zones))[Z.HOTSPOT_COLUMNS]

    # 3. Final phase: canopy height + assets ---------------------------------
    reach_track = reach_wire = reach_hotspots = assets = sens = None
    reach_layers = {}
    if not args.draft:
        print(
            "Canopy height (Meta/WRI 1 m); first run downloads ~2-3 GB of tile strips..."
        )
        max_h, m, h, d = canopy.tree_cells(route, len(segments))
        reach_track, _, _ = canopy.reach_stretches(m, h, d, L, layer="track")
        reach_wire, wire_h, wire_d = canopy.reach_stretches(m, h, d, L, layer="wire")
        segments = canopy.add_segment_fields(segments, max_h, reach_track, reach_wire)
        print(
            f"Can reach: track {len(reach_track)} stretches, "
            f"wire ({C.CONTACT_WIRE_HEIGHT_M:g} m) {len(reach_wire)} stretches"
        )
        reach_layers = {
            "Tree can reach the track (height >= distance)": reach_track,
            f"Tree can reach the contact wire ({C.CONTACT_WIRE_HEIGHT_M:g} m above rails)": reach_wire,
        }

        t = Z.stretches_table(
            route,
            hubs,
            reach_wire,
            extra={
                "zone": [Z.worst_zone(zones, s, e) for s, e in reach_wire],
                "reason": "reach_wire",
                "max_tree_height_m": np.round(wire_h, 1),
                "min_tree_dist_m": np.round(wire_d, 1),
            },
        )
        t = t.sort_values("length_m", ascending=False).head(C.HOTSPOTS_ZONE1)
        t.insert(0, "rank", range(1, len(t) + 1))
        reach_hotspots = finish_hotspots(t.reset_index(drop=True))[
            [*Z.HOTSPOT_COLUMNS, "max_tree_height_m", "min_tree_dist_m"]
        ]

        sens = canopy.sensitivity(segments, m, h, d, L)
        sens.to_csv(out / "sensitivity.csv", index=False)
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
    summary = Z.summary_table(L, zones, reach_layers)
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
                "min_tree_dist_m": None if args.draft else C.MIN_TREE_DIST_M,
                "min_tree_height_m": None if args.draft else C.MIN_TREE_HEIGHT_M,
                "reach_margin_m": None if args.draft else C.REACH_MARGIN_M,
                "contact_wire_height_m": None
                if args.draft
                else C.CONTACT_WIRE_HEIGHT_M,
            },
            indent=2,
            ensure_ascii=False,
        )
    )

    # 5. Maps -----------------------------------------------------------------
    ranked = reach_hotspots if reach_hotspots is not None else hotspots
    maps.static_map(
        out / "corridor_forest_risk_map.png",
        route,
        hubs,
        zones,
        forest,
        ranked,
        reach_wire=reach_wire,
        data_date=info["snapshot_date"],
        settlements=settlements,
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
        reach_track=reach_track,
        reach_wire=reach_wire,
        assets=assets,
    )

    # 6. Print the slide numbers ----------------------------------------------
    pd.set_option("display.width", 200)
    print(
        f"\n=== Tree-fall screening summary (OSM snapshot {info['snapshot_date']}) ==="
    )
    print(summary.to_string(index=False))
    if sens is not None:
        print("\nCan reach, over the sensitivity grid (min distance x min height):")
        for layer in ("wire", "track"):
            print(f"  {layer:5s}: {canopy.headline_range(sens, layer)}")
        print(sens.to_string(index=False))
    print("\nTop hotspots:")
    print(ranked.head(10).to_string(index=False))
    print(f"\nOutputs written to {out}")


if __name__ == "__main__":
    main()
