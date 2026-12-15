"""Static PNG (for slides) and interactive HTML map."""

import textwrap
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
from matplotlib.patches import ConnectionPatch
from matplotlib.transforms import Bbox
from shapely.geometry import box
from shapely.ops import substring
from zones import ZONE_LABELS

# Colour-blind-safe picks from seaborn's "colorblind" palette, checked as a set
# (all pairs, deutan/protan and normal vision) against the light-grey basemap.
# Zone 3 is "not flagged", so it gets a neutral grey instead of a hue.
REACH_COLOR = "#D55E00"  # tree can reach the contact wire (vermillion)
ZONE_COLORS = {1: "#CC78BC", 2: "#0173B2", 3: "#7F7F7F"}
FOREST_COLOR, FOREST_EDGE = "#65A30D", "#3F6212"
INK = "#0F172A"
MUTED = "#475569"
# layout in figure coordinates. The inset is square, centred in its slot, and the
# caption and legend start at its visible left edge.
TITLE_Y, SUBTITLE_Y = 0.92, 0.88
INSET_SLOT = (0.67, 0.395, 0.31, 0.44)
CAPTION_Y, LEGEND_Y = 0.37, 0.255
FOOTER_Y = 0.06
# white strips above the title and under the footer that are cropped away (inches)
CROP_TOP_IN, CROP_BOTTOM_IN = 0.315, 0.405
# settlements are named in the zoom only if they lie this far inside its edge (m)
PLACE_LABEL_MARGIN_M = 300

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


def _clusters(ranked, route, max_gap_km: float = 8.0):
    """Group the top hotspots that sit close together, so their numbers don't overlap."""
    top = ranked.head(C.HOTSPOTS_ON_MAP).assign(
        mid=lambda t: (t["km_start"] + t["km_end"]) / 2
    )
    top = top.sort_values("mid")
    groups, cur = [], [top.iloc[0]]
    for _, row in top.iloc[1:].iterrows():
        if row["mid"] - cur[-1]["mid"] <= max_gap_km:
            cur.append(row)
        else:
            groups.append(cur)
            cur = [row]
    groups.append(cur)
    out = []
    for g in groups:
        mid_km = float(np.mean([r["mid"] for r in g]))
        p = route.interpolate(mid_km * 1000)
        out.append(
            (
                p.x,
                p.y,
                ",".join(str(r["rank"]) for r in sorted(g, key=lambda r: r["rank"])),
            )
        )
    return out


def _caption(top) -> str:
    """2-3 lines on the top hotspot: where, how long, tallest tree, distance, why."""
    lines = [
        f"#1  {top['location']}" if top.get("location") else f"#1  {top['segment_id']}"
    ]
    lines.append(
        f"{top['length_m']:.0f} m of track, {top['km_start']:.1f}-{top['km_end']:.1f} km "
        "from Vilnius"
    )
    if top["reason"] == "reach_wire":
        why = (
            "Not mapped as forest in OSM (tree belt)."
            if top["zone"] == 3
            else f"In OSM forest Zone {top['zone']}."
        )
        lines.append(
            f"Tallest tree {top['max_tree_height_m']:.0f} m, closest {top['min_tree_dist_m']:.0f} m "
            f"from the track: can reach the wires. {why}"
        )
    else:
        lines.append(f"Flagged as OSM forest Zone {top['zone']} (forest distance only)")
    return "\n".join(
        textwrap.fill(line, 62, subsequent_indent="    ") for line in lines
    )


def static_map(
    path,
    route,
    hubs,
    zones,
    forest,
    ranked,
    reach_wire=None,
    data_date="",
    settlements=None,
):
    """Slide map: line coloured by zone, wire-reach stretches, numbered top hotspots,
    and a zoom on hotspot #1 with a caption. Legend and inset sit beside the map."""
    lines = _zone_lines(route, zones)
    reach = (
        stretches_gdf(route, reach_wire)
        if reach_wire is not None and len(reach_wire)
        else None
    )
    fig = plt.figure(figsize=(17, 9))
    ax = fig.add_axes((0.01, 0.07, 0.64, 0.80))
    styles = ((3, 1.8, 3), (2, 3.4, 4), (1, 4.2, 5))
    for k, lw, z in styles:
        if not lines[k].empty:
            lines[k].plot(ax=ax, color=to_rgb(ZONE_COLORS[k]), linewidth=lw, zorder=z)
    if reach is not None:
        reach.plot(ax=ax, color=to_rgb(REACH_COLOR), linewidth=5.5, zorder=6)

    hubs.plot(
        ax=ax,
        color=to_rgb(INK),
        edgecolor="white",
        markersize=50,
        linewidth=1.4,
        zorder=7,
    )
    for _, row in hubs.iterrows():
        ax.annotate(
            row["station"],
            xy=(row.geometry.x, row.geometry.y),
            xytext=(6, -14),
            textcoords="offset points",
            fontsize=10.5,
            fontweight="bold",
            color=INK,
            bbox={
                "boxstyle": "round,pad=0.2",
                "fc": "white",
                "ec": "#CBD5E1",
                "alpha": 0.9,
            },
            zorder=8,
        )

    xmin, ymin, xmax, ymax = route.bounds
    ax.set_xlim(xmin - 20_000, xmax + 20_000)
    ax.set_ylim(ymin - 22_000, ymax + 18_000)
    ax.set_aspect("equal")

    # Numbered markers for the top hotspots (close ones share a marker). Each marker
    # takes the first offset that does not overlap a station label or another marker.
    fig.draw_without_rendering()  # lay out text so extents are known
    taken = [t.get_window_extent() for t in ax.texts]
    offsets = (
        (-26, -20),
        (-26, 20),
        (26, 20),
        (26, -20),
        (0, -30),
        (0, 30),
        (-40, 0),
        (40, 0),
    )
    for x, y, label in _clusters(ranked, route):
        for dx, dy in offsets:
            ann = ax.annotate(
                label,
                xy=(x, y),
                xytext=(dx, dy),
                textcoords="offset points",
                ha="center",
                va="center",
                fontsize=10,
                fontweight="bold",
                color="white",
                bbox={"boxstyle": "round,pad=0.3", "fc": INK, "ec": "white", "lw": 1.2},
                arrowprops={"arrowstyle": "-", "color": INK, "lw": 1.2},
                zorder=9,
            )
            box_px = ann.get_window_extent().expanded(1.15, 1.3)
            if not any(box_px.overlaps(b) for b in taken):
                taken.append(box_px)
                break
            ann.remove()

    basemap(ax, ESRI_GRAY, 8)

    # 50 km scale bar + north arrow (bottom right of the map)
    mx, my = xmax - 50_000, ymin - 14_000
    ax.plot([mx, mx + 50_000], [my, my], color=INK, linewidth=3, zorder=10)
    ax.text(
        mx + 25_000,
        my + 2500,
        "50 km",
        ha="center",
        fontsize=11,
        fontweight="bold",
        color=INK,
    )
    ax.annotate(
        "N",
        xy=(xmax + 12_000, my + 9000),
        xytext=(xmax + 12_000, my - 3000),
        ha="center",
        va="center",
        fontsize=11,
        fontweight="bold",
        color=INK,
        arrowprops={"arrowstyle": "-|>", "lw": 2, "color": INK},
        zorder=10,
    )
    ax.set_axis_off()

    # Zoom on hotspot #1, beside the map, with leader lines from its box
    top = ranked.iloc[0]
    p = route.interpolate((top["km_start"] + top["km_end"]) * 500)
    half = 1_500
    ib = (p.x - half, p.y - half, p.x + half, p.y + half)
    ax.add_patch(
        mpatches.Rectangle(
            (ib[0], ib[1]),
            2 * half,
            2 * half,
            fill=False,
            ec=INK,
            lw=1.4,
            ls="--",
            zorder=9,
        )
    )
    ax_in = fig.add_axes(INSET_SLOT)
    fin = forest.clip(box(*ib).buffer(200))
    if not fin.empty:
        fin.plot(
            ax=ax_in,
            color=to_rgb(FOREST_COLOR),
            alpha=0.45,
            edgecolor=to_rgb(FOREST_EDGE),
            linewidth=0.6,
            zorder=2,
        )
    for k, lw, z in styles:
        sub = lines[k].clip(box(*ib))
        if not sub.empty:
            sub.plot(ax=ax_in, color=to_rgb(ZONE_COLORS[k]), linewidth=lw + 1, zorder=z)
    if reach is not None:
        sub = reach.clip(box(*ib))
        if not sub.empty:
            sub.plot(ax=ax_in, color=to_rgb(REACH_COLOR), linewidth=7, zorder=6)
    ax_in.set_xlim(ib[0], ib[2])
    ax_in.set_ylim(ib[1], ib[3])
    basemap(ax_in, ESRI_GRAY, 14)
    if settlements is not None:
        inner = box(*ib).buffer(-PLACE_LABEL_MARGIN_M)
        for _, place in settlements[settlements.within(inner)].iterrows():
            ax_in.text(
                place.geometry.x,
                place.geometry.y,
                place["name"],
                ha="center",
                va="center",
                fontsize=10,
                fontweight="bold",
                color=INK,
                bbox={
                    "boxstyle": "round,pad=0.2",
                    "fc": "white",
                    "ec": "#CBD5E1",
                    "alpha": 0.9,
                },
                zorder=8,
            )
    ax_in.set_xticks([])
    ax_in.set_yticks([])
    ax_in.set_xlabel("")
    ax_in.set_ylabel("")
    for sp in ax_in.spines.values():
        sp.set_visible(True)
        sp.set_edgecolor(INK)
        sp.set_linewidth(1.2)
    sx, sy = ib[2] - 1_250, ib[1] + 260
    ax_in.plot([sx, sx + 1_000], [sy, sy], color=INK, linewidth=2.5, zorder=10)
    ax_in.text(
        sx + 500, sy + 80, "1 km", ha="center", fontsize=9, fontweight="bold", color=INK
    )
    ax_in.set_title(
        "Zoom on hotspot #1 (3 × 3 km)", fontsize=11, fontweight="bold", loc="left"
    )
    for corner_main, corner_in in (((ib[2], ib[3]), (0, 1)), ((ib[2], ib[1]), (0, 0))):
        fig.add_artist(
            ConnectionPatch(
                xyA=corner_main,
                coordsA=ax.transData,
                xyB=corner_in,
                coordsB=ax_in.transAxes,
                color=INK,
                lw=0.9,
                ls="--",
                alpha=0.7,
                zorder=20,
            )
        )
    ax_in.set_aspect("equal")
    ax_in.apply_aspect()
    inset_left = ax_in.get_position().x0
    fig.text(
        inset_left,
        CAPTION_Y,
        _caption(top),
        fontsize=10,
        color=INK,
        va="top",
        linespacing=1.5,
    )

    handles: list[Artist] = []
    if reach is not None:
        handles.append(
            mlines.Line2D(
                [],
                [],
                color=REACH_COLOR,
                lw=5,
                label=f"A tree can reach the contact wire ({C.CONTACT_WIRE_HEIGHT_M:g} m)",
            )
        )
    handles += [
        mlines.Line2D([], [], color=ZONE_COLORS[k], lw=lw, label=ZONE_LABELS[k])
        for k, lw in ((1, 4.2), (2, 3.4), (3, 1.8))
    ]
    handles += [
        mpatches.Patch(
            facecolor=FOREST_COLOR,
            alpha=0.6,
            edgecolor=FOREST_EDGE,
            lw=1.2,
            label="Forest / wood (OSM), in the zoom",
        ),
        mlines.Line2D(
            [],
            [],
            ls="none",
            marker="s",
            ms=11,
            mfc=INK,
            mec="white",
            label=f"Top {C.HOTSPOTS_ON_MAP} hotspots, numbered by rank",
        ),
    ]
    fig.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(inset_left, LEGEND_Y),
        borderaxespad=0,
        borderpad=0,
        fontsize=10,
        title="Tree-fall screening",
        title_fontsize=11,
        alignment="left",
        frameon=False,
    )

    km = route.length / 1000
    fig.text(
        0.01,
        TITLE_Y,
        "Railway line: tree-fall risk screening",
        fontsize=16,
        fontweight="bold",
        color=INK,
    )
    fig.text(
        0.01,
        SUBTITLE_Y,
        f"{' - '.join(hubs['station'])} ({km:.1f} km route)",
        fontsize=12,
        color=INK,
    )
    fig.text(
        0.01,
        FOOTER_Y,
        "Screening only: OSM forest outlines are approximate and the canopy model has metre-level "
        "errors. Every flagged stretch needs a field check. "
        f"Data: © OpenStreetMap contributors (Geofabrik extract {data_date})."
        + (" Canopy height: Meta/WRI 2024, CC BY 4.0." if reach is not None else ""),
        fontsize=8.5,
        color=MUTED,
    )
    width_in, height_in = fig.get_size_inches()
    fig.savefig(
        path,
        dpi=200,
        bbox_inches=Bbox([[0, CROP_BOTTOM_IN], [width_in, height_in - CROP_TOP_IN]]),
    )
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
    reach_track=None,
    reach_wire=None,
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

    reach_layers = (
        (
            "A tree can reach the track (height >= distance)",
            reach_track,
            {"color": REACH_COLOR, "weight": 4, "opacity": 0.9, "dashArray": "6 6"},
            False,
        ),
        (
            f"A tree can reach the contact wire ({C.CONTACT_WIRE_HEIGHT_M:g} m)",
            reach_wire,
            {"color": REACH_COLOR, "weight": 8, "opacity": 0.85},
            True,
        ),
    )
    for name, iv, style, show in reach_layers:
        if iv is None or not len(iv):
            continue
        r = stretches_gdf(route, iv)
        r["length_m"] = r["length_m"].round(1)
        fg = folium.FeatureGroup(name=name, show=show)
        folium.GeoJson(
            r.to_crs(C.EXPORT_CRS),
            style_function=lambda _, st=style: st,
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
        hotspots, "Hotspots: forest distance", ZONE_COLORS[1], reach_hotspots is None
    )
    if reach_hotspots is not None:
        hotspot_layer(
            reach_hotspots, "Hotspots: tree can reach the wires", REACH_COLOR, True
        )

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
