"""Route the Vilnius-Klaipėda mainline through the OSM running-line graph."""

from itertools import pairwise

import config as C
import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from shapely.geometry import LineString


def _build_graph(rail: gpd.GeoDataFrame) -> nx.Graph:
    """Vertex-level graph; edge weight = length x penalty."""
    G = nx.Graph()
    lines = rail.explode(index_parts=False)
    for geom, usage, service, elec in zip(
        lines.geometry, lines["usage"], lines["service"], lines["electrified"]
    ):
        if isinstance(service, str):
            factor, kind = C.SERVICE_WEIGHT, "service"
        else:
            factor, kind = (1.0 if usage == "main" else C.NON_MAIN_WEIGHT), "track"
            if elec == "no":
                factor *= C.NON_ELECTRIFIED_WEIGHT
        coords = [(round(x, 2), round(y, 2)) for x, y in geom.coords]
        for u, v in pairwise(coords):
            if u == v:
                continue
            d = float(np.hypot(v[0] - u[0], v[1] - u[1]))
            w = d * factor
            if not G.has_edge(u, v) or w < G[u][v]["weight"]:
                G.add_edge(u, v, weight=w, kind=kind)

    nodes = list(G.nodes)
    tree = cKDTree(np.array(nodes))
    for i, j in tree.query_pairs(r=C.SNAP_TOLERANCE_M):
        u, v = nodes[i], nodes[j]
        if not G.has_edge(u, v):
            G.add_edge(
                u, v, weight=float(np.hypot(u[0] - v[0], u[1] - v[1])), kind="snap"
            )

    # Last-resort bridges between line ends only (deg 1), heavily penalised.
    ends = [n for n in nodes if G.degree(n) == 1]
    tree_e = cKDTree(np.array(ends))
    for i, j in tree_e.query_pairs(r=C.GAP_BRIDGE_M):
        u, v = ends[i], ends[j]
        if not G.has_edge(u, v):
            d = float(np.hypot(u[0] - v[0], u[1] - v[1]))
            G.add_edge(u, v, weight=d * C.GAP_BRIDGE_WEIGHT, kind="bridge")
    return G


def hubs_gdf() -> gpd.GeoDataFrame:
    names = list(C.HUB_STATIONS)
    lon, lat = zip(*C.HUB_STATIONS.values())
    return gpd.GeoDataFrame(
        {"station": names}, geometry=gpd.points_from_xy(lon, lat), crs=C.EXPORT_CRS
    ).to_crs(C.CALC_CRS)


def build_route(rail: gpd.GeoDataFrame):
    """Return (route LineString in EPSG:3346, hubs with km, legs table)."""
    G = _build_graph(rail)
    main = G.subgraph(max(nx.connected_components(G), key=len)).copy()
    node_list = list(main.nodes)
    tree = cKDTree(np.array(node_list))

    hubs = hubs_gdf()
    via = hubs.set_index("station").loc[C.ROUTE_VIA]
    snapped = []
    for p in via.geometry:
        _, i = tree.query([p.x, p.y])
        snapped.append(node_list[int(i)])

    coords, legs = [], []
    for i in range(len(snapped) - 1):
        path = nx.shortest_path(main, snapped[i], snapped[i + 1], weight="weight")
        kinds = [main[a][b]["kind"] for a, b in pairwise(path)]
        seg_len = [float(np.hypot(b[0] - a[0], b[1] - a[1])) for a, b in pairwise(path)]
        bridges = [l for k, l in zip(kinds, seg_len) if k == "bridge"]
        service = sum(l for k, l in zip(kinds, seg_len) if k == "service")
        legs.append(
            {
                "from": C.ROUTE_VIA[i],
                "to": C.ROUTE_VIA[i + 1],
                "length_km": sum(seg_len) / 1000.0,
                "service_track_m": round(service, 1),
                "gap_bridges": len(bridges),
                "gap_bridge_m": round(sum(bridges), 1),
            }
        )
        coords.extend(path if not coords else path[1:])

    route = LineString(coords)
    hubs["km"] = [route.project(p) / 1000.0 for p in hubs.geometry]
    hubs["dist_to_route_m"] = [route.distance(p) for p in hubs.geometry]
    legs = pd.DataFrame(legs)
    return route, hubs, legs


def check_route(route: LineString, hubs: gpd.GeoDataFrame, legs: pd.DataFrame) -> None:
    print("\nRouted legs (check against timetable distances):")
    print(legs.to_string(index=False, float_format=lambda v: f"{v:.1f}"))
    total = route.length / 1000.0
    print(f"Total route length: {total:.1f} km")
    if abs(total - C.EXPECTED_ROUTE_KM) > C.ROUTE_KM_TOLERANCE * C.EXPECTED_ROUTE_KM:
        print(
            f"WARNING: route length differs from ~{C.EXPECTED_ROUTE_KM:.0f} km by more "
            f"than {C.ROUTE_KM_TOLERANCE:.0%}: check the map for wrong routing."
        )
    print("Hub stations along the route:")
    print(
        hubs[["station", "km", "dist_to_route_m"]].to_string(
            index=False, float_format=lambda v: f"{v:.1f}"
        )
    )
    if not hubs["km"].is_monotonic_increasing:
        print(
            "WARNING: hub stations are not in km order: the route doubles back somewhere."
        )
    if not route.is_simple:
        print(
            "WARNING: the route crosses or overlaps itself: check for doubled-back sections."
        )
    if legs["gap_bridges"].sum():
        print(
            "WARNING: route uses gap bridges (mapping gaps in OSM); inspect them on the map."
        )
