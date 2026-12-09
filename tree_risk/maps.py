"""Static PNG (for slides) and interactive HTML map."""

import time

import contextily as ctx
import folium
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import config as C
import matplotlib.lines as mlines
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import requests
from matplotlib.artist import Artist
from matplotlib.colors import to_rgb
from mpl_toolkits.axes_grid1.inset_locator import inset_axes
from shapely.geometry import box
from shapely.ops import substring
from zones import ZONE_LABELS

ZONE_COLORS = {1: "#DC2626", 2: "#D97706", 3: "#2B6CB0"}
REACH_COLOR = "#7E22CE"
FOREST_COLOR, FOREST_EDGE = "#65A30D", "#4D7C0F"
INK = "#0F172A"

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "font.size": 10,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "legend.framealpha": 0.92,
        "legend.edgecolor": "#CBD5E1",
    }
)


# Esri basemaps (tile URL, required credit). The licence requires the credit on the map.
_ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/{}/MapServer/tile/{{z}}/{{y}}/{{x}}"
ESRI_GRAY = (
    _ESRI.format("Canvas/World_Light_Gray_Base"),
    "Tiles (C) Esri -- Esri, DeLorme, NAVTEQ",
)
ESRI_TOPO = (
    _ESRI.format("World_Topo_Map"),
    (
        "Tiles (C) Esri -- Esri, DeLorme, NAVTEQ, TomTom, Intermap, iPC, USGS, FAO, NPS, "
        "NRCAN, GeoBase, Kadaster NL, Ordnance Survey, Esri Japan, METI, "
        "Esri China (Hong Kong), and the GIS User Community"
    ),
)


def basemap(ax, tiles: tuple[str, str], zoom: int) -> None:
    """Add a basemap with its credit; retry, then carry on without it."""
    url, credit = tiles
    err: Exception | None = None
    for attempt in range(4):
        try:
            ctx.add_basemap(
                ax, crs=C.CALC_CRS, source=url, attribution=credit, zoom=zoom
            )
            return
        except (requests.RequestException, OSError) as e:  # tile server hiccups
            err = e
            time.sleep(3 * (attempt + 1))
    print(f"WARNING: basemap not added ({type(err).__name__}); map saved without it")


def stretches_gdf(route, iv: np.ndarray, **cols) -> gpd.GeoDataFrame:
    geoms = [substring(route, s, e) for s, e in iv]
    return gpd.GeoDataFrame(
        {
            "km_start": iv[:, 0] / 1000,
            "km_end": iv[:, 1] / 1000,
            "length_m": iv[:, 1] - iv[:, 0],
            **cols,
        },
        geometry=geoms,
        crs=C.CALC_CRS,
    )


def _zone_lines(route, zones):
    return {k: stretches_gdf(route, zones[k]) for k in (1, 2, 3)}


def static_map(path, route, hubs, zones, forest, hotspot, reach=None, data_date=""):
    lines = _zone_lines(route, zones)
    fig, ax = plt.subplots(figsize=(13, 8))
    for k, lw, z in ((3, 2.4, 3), (2, 3.8, 4), (1, 4.6, 5)):
        if not lines[k].empty:
            lines[k].plot(ax=ax, color=ZONE_COLORS[k], linewidth=lw, zorder=z)
    if reach is not None and len(reach):
        stretches_gdf(route, reach).plot(
            ax=ax, color=to_rgb(REACH_COLOR), linewidth=5.5, zorder=6
        )

    hubs.plot(
        ax=ax,
        color=to_rgb(INK),
        edgecolor="white",
        markersize=58,
        linewidth=1.4,
        zorder=7,
    )
    for _, row in hubs.iterrows():
        ax.annotate(
            row["station"],
            xy=(row.geometry.x, row.geometry.y),
            xytext=(6, 6),
            textcoords="offset points",
            fontsize=11,
            fontweight="bold",
            color=INK,
            bbox={
                "boxstyle": "round,pad=0.22",
                "fc": "white",
                "ec": "#CBD5E1",
                "alpha": 0.92,
            },
            zorder=8,
        )

    xmin, ymin, xmax, ymax = route.bounds
    ax.set_xlim(xmin - 26_000, xmax + 26_000)
    ax.set_ylim(ymin - 25_000, ymax + 25_000)
    basemap(ax, ESRI_GRAY, 8)

    # Inset: 3 x 3 km around the top hotspot
    cx, cy = hotspot["x"], hotspot["y"]
    half = 1_500
    ib = (cx - half, cy - half, cx + half, cy + half)
    gpd.GeoSeries([box(*ib)], crs=C.CALC_CRS).boundary.plot(
        ax=ax, color=to_rgb(INK), linestyle="--", linewidth=1.3, zorder=9
    )
    ax_in = inset_axes(ax, width="32%", height="40%", loc="lower left", borderpad=1.4)
    fin = forest.clip(box(*ib).buffer(200))
    if not fin.empty:
        fin.plot(
            ax=ax_in,
            color=FOREST_COLOR,
            alpha=0.38,
            edgecolor=FOREST_EDGE,
            linewidth=0.5,
            zorder=2,
        )
    for k, lw, z in ((3, 2.8, 3), (2, 4.0, 4), (1, 4.8, 5)):
        sub = lines[k].clip(box(*ib))
        if not sub.empty:
            sub.plot(ax=ax_in, color=ZONE_COLORS[k], linewidth=lw, zorder=z)
    if reach is not None and len(reach):
        sub = stretches_gdf(route, reach).clip(box(*ib))
        if not sub.empty:
            sub.plot(
                ax=ax_in, color=to_rgb(REACH_COLOR), linewidth=6, zorder=6, alpha=0.85
            )
    ax_in.set_xlim(ib[0], ib[2])
    ax_in.set_ylim(ib[1], ib[3])
    basemap(ax_in, ESRI_GRAY, 14)
    ax_in.set_xticks([])
    ax_in.set_yticks([])
    ax_in.set_xlabel("")
    ax_in.set_ylabel("")
    for sp in ax_in.spines.values():
        sp.set_visible(True)
        sp.set_edgecolor(INK)
        sp.set_linewidth(1.2)
    ax_in.set_title(
        f"Top hotspot: {hotspot['label']} (3 × 3 km)",
        fontsize=10,
        fontweight="bold",
        pad=4,
    )
    sx, sy = ib[2] - 1_250, ib[1] + 250
    ax_in.plot([sx, sx + 1_000], [sy, sy], color=INK, linewidth=2.5, zorder=10)
    ax_in.text(
        sx + 500, sy + 90, "1 km", ha="center", fontsize=9, fontweight="bold", color=INK
    )

    # 50 km scale bar + north arrow
    mx, my = xmax - 35_000, ymin - 14_000
    ax.plot([mx, mx + 50_000], [my, my], color=INK, linewidth=3, zorder=10)
    ax.text(
        mx + 25_000,
        my + 3000,
        "50 km",
        ha="center",
        fontsize=12,
        fontweight="bold",
        color=INK,
    )
    ax.annotate(
        "N",
        xy=(xmax + 22_000, my + 9000),
        xytext=(xmax + 22_000, my - 4000),
        ha="center",
        va="center",
        fontsize=11,
        fontweight="bold",
        color=INK,
        arrowprops={"arrowstyle": "-|>", "lw": 2, "color": INK},
        zorder=10,
    )

    handles: list[Artist] = [
        mlines.Line2D([], [], color=ZONE_COLORS[k], lw=3.5, label=ZONE_LABELS[k])
        for k in (1, 2, 3)
    ]
    if reach is not None:
        handles.append(
            mlines.Line2D(
                [],
                [],
                color=REACH_COLOR,
                lw=5,
                label="A tree can reach the line (canopy height)",
            )
        )
    handles.append(
        mpatches.Patch(
            facecolor=FOREST_COLOR,
            alpha=0.38,
            edgecolor=FOREST_EDGE,
            label="Forest / wood (OSM), inset",
        )
    )
    ax.legend(
        handles=handles,
        loc="upper right",
        title="Tree-fall screening",
        title_fontsize=12,
        fontsize=10,
    )

    ax.set_axis_off()
    km = route.length / 1000
    ax.set_title(
        "Vilnius–Klaipėda mainline: tree-fall risk screening\n"
        f"{' – '.join(hubs['station'])} ({km:.1f} km route)",
        loc="left",
        pad=12,
    )
    fig.text(
        0.01,
        0.01,
        f"Screening only: OSM forest outlines are approximate; Zone 1 needs a field check. "
        f"Data: © OpenStreetMap contributors (Geofabrik extract {data_date})"
        + ("; canopy height: Meta/WRI 2024, CC BY 4.0." if reach is not None else "."),
        fontsize=8,
        color="#475569",
    )
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def web_map(
    path,
    route,
    hubs,
    zones,
    forest,
    segments,
    hotspots,
    reach_hotspots=None,
    reach=None,
    assets=None,
):
    m = folium.Map(location=[55.45, 23.40], zoom_start=8, tiles=None)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap").add_to(m)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        attr="Tiles &copy; Esri &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors",
        name="Light grey (Esri)",
    ).add_to(m)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community",
        name="Satellite (Esri)",
    ).add_to(m)

    # Forest near the track only (keeps the file small), simplified for display
    near = forest.clip(route.buffer(100))
    near = near.assign(geometry=near.geometry.simplify(1.0))[["forest_tag", "geometry"]]
    fg = folium.FeatureGroup(name="Forest / wood within 100 m (OSM)", show=True)
    folium.GeoJson(
        near.to_crs(C.EXPORT_CRS),
        style_function=lambda _: {
            "fillColor": FOREST_COLOR,
            "color": FOREST_EDGE,
            "weight": 0.6,
            "fillOpacity": 0.3,
        },
    ).add_to(fg)
    fg.add_to(m)

    seg_cols = [c for c in segments.columns if c != "geometry"]
    fg = folium.FeatureGroup(name="1 km segments (colour = worst zone)", show=True)
    folium.GeoJson(
        segments.to_crs(C.EXPORT_CRS),
        style_function=lambda f: {
            "color": ZONE_COLORS[f["properties"]["worst_zone"]],
            "weight": 3,
            "opacity": 0.35,
        },
        tooltip=folium.GeoJsonTooltip(fields=seg_cols),
    ).add_to(fg)
    fg.add_to(m)

    for k in (2, 1):
        z = stretches_gdf(route, zones[k])
        z["length_m"] = z["length_m"].round(1)
        fg = folium.FeatureGroup(name=ZONE_LABELS[k], show=True)
        folium.GeoJson(
            z.to_crs(C.EXPORT_CRS),
            style_function=lambda _, c=ZONE_COLORS[k]: {
                "color": c,
                "weight": 6,
                "opacity": 0.95,
            },
            tooltip=folium.GeoJsonTooltip(fields=["km_start", "km_end", "length_m"]),
        ).add_to(fg)
        fg.add_to(m)

    if reach is not None and len(reach):
        r = stretches_gdf(route, reach)
        r["length_m"] = r["length_m"].round(1)
        fg = folium.FeatureGroup(
            name="A tree can reach the line (canopy height)", show=True
        )
        folium.GeoJson(
            r.to_crs(C.EXPORT_CRS),
            style_function=lambda _: {
                "color": REACH_COLOR,
                "weight": 8,
                "opacity": 0.8,
            },
            tooltip=folium.GeoJsonTooltip(fields=["km_start", "km_end", "length_m"]),
        ).add_to(fg)
        fg.add_to(m)

    def hotspot_layer(df, name, color, show):
        fg = folium.FeatureGroup(name=name, show=show)
        for _, h in df.iterrows():
            html = "<br>".join(f"<b>{k}</b>: {v}" for k, v in h.items())
            folium.CircleMarker(
                [h["lat"], h["lon"]],
                radius=7,
                color=INK,
                weight=1.5,
                fill=True,
                fill_color=color,
                fill_opacity=0.95,
                tooltip=f"#{h['rank']} {h['segment_id']} ({h['length_m']:.0f} m)",
                popup=folium.Popup(html, max_width=300),
            ).add_to(fg)
        fg.add_to(m)

    hotspot_layer(
        hotspots, "Hotspots: forest distance", "#FDE047", reach_hotspots is None
    )
    if reach_hotspots is not None:
        hotspot_layer(reach_hotspots, "Hotspots: tree can reach", "#F0ABFC", True)

    if assets is not None and not assets.empty:
        fg = folium.FeatureGroup(
            name="Assets: level crossings & traction substations", show=False
        )
        style = {
            "level_crossing": ("#0EA5E9", 4),
            "pedestrian_crossing": ("#94A3B8", 3),
            "traction_substation": ("#F97316", 8),
        }
        for _, a in assets.to_crs(C.EXPORT_CRS).iterrows():
            color, r = style[a["asset_type"]]
            folium.CircleMarker(
                [a.geometry.y, a.geometry.x],
                radius=r,
                color=color,
                fill=True,
                fill_opacity=0.9,
                weight=1,
                tooltip=f"{a['asset_type']} {a['name'] or ''} ({a['segment_id']})",
            ).add_to(fg)
        fg.add_to(m)

    for _, h in hubs.to_crs(C.EXPORT_CRS).iterrows():
        folium.CircleMarker(
            [h.geometry.y, h.geometry.x],
            radius=6,
            color=INK,
            fill=True,
            fill_color="white",
            fill_opacity=1.0,
            tooltip=f"{h['station']} (km {h['km']:.1f})",
        ).add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    m.save(path)


def junction_checks(path, route, hubs, rail):
    """One panel per hub: route vs all OSM tracks, to check the routing by eye."""
    n = len(hubs)
    fig, axes = plt.subplots(2, (n + 1) // 2, figsize=(5 * ((n + 1) // 2), 10))
    route_g = gpd.GeoSeries([route], crs=C.CALC_CRS)
    for ax, (_, h) in zip(axes.flat, hubs.iterrows()):
        win = box(
            h.geometry.x - 2500,
            h.geometry.y - 2500,
            h.geometry.x + 2500,
            h.geometry.y + 2500,
        )
        tr = rail.clip(win)
        if not tr.empty:
            tr[tr["service"].notna()].plot(ax=ax, color="#94A3B8", linewidth=0.7)
            tr[tr["service"].isna()].plot(ax=ax, color="#334155", linewidth=1.2)
        route_g.clip(win).plot(ax=ax, color=to_rgb("#DC2626"), linewidth=3, alpha=0.7)
        ax.plot(h.geometry.x, h.geometry.y, "o", color="white", mec=INK, ms=8)
        ax.set_xlim(win.bounds[0], win.bounds[2])
        ax.set_ylim(win.bounds[1], win.bounds[3])
        basemap(ax, ESRI_TOPO, 14)
        ax.set_title(f"{h['station']} (km {h['km']:.1f})")
        ax.set_xticks([])
        ax.set_yticks([])
    for ax in list(axes.flat)[n:]:
        ax.set_visible(False)
    fig.suptitle(
        "Routing check: red = routed mainline, dark = running lines, grey = station tracks (5 × 5 km)"
    )
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
