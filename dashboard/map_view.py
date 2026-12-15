"""
Folium map of the line: priority, tree risk layers, hotspots, forecast points, assets and
sensors
"""

import folium
import geopandas as gpd
import pandas as pd
from branca.element import MacroElement, Template

import config
from places import Stations, point_label
from sensors import latest_readings, readings_until, sensor_threshold

LAYER_PRIORITY = "Priority (weather alert and tree risk)"
LAYER_REACH_WIRE = "Trees tall enough to hit the wires"
LAYER_REACH_TRACK = "Trees tall enough to fall on the track"
LAYER_ZONES = "Forest within 10 m of the track"
LAYER_HOTSPOTS = "Top tree hotspots"
LAYER_POINTS = "Forecast points"
LAYER_ASSETS = "Level crossings and substations"
LAYER_SENSORS = "Sensors (simulated)"
SPARKLINE_WIDTH_PX = 180
SPARKLINE_HEIGHT_PX = 40
SENSOR_ICON_SIZE_PX = 26
SENSOR_POPUP_WIDTH_PX = 240

LAYER_EXPLANATIONS = {
    LAYER_PRIORITY: "The line coloured by what to do now, from the weather alerts and the "
    "tree risk on each 1 km stretch. Shown at start.",
    LAYER_REACH_WIRE: "Stretches where at least one tree is tall enough to hit the overhead "
    "wires if it falls. This is the main tree risk.",
    LAYER_REACH_TRACK: "Stretches where a tree is tall enough to block the track, even if "
    "it cannot reach the wires.",
    LAYER_ZONES: "Mapped forest within 6 m or 6-10 m of the track. "
    "Many risky trees stand in tree belts that are not mapped as forest, so this layer "
    "misses some risk.",
    LAYER_HOTSPOTS: "The longest stretches where trees can hit the wires, ranked.",
    LAYER_POINTS: "Places where the weather forecast is taken. Each covers the nearby line.",
    LAYER_ASSETS: "Road level crossings and traction substations near the line "
    "(substations are incomplete in open data).",
    LAYER_SENSORS: "Simulated sensor data, no real hardware: weather stations at two tree "
    "hotspots, rail temperature sensors on open stretches and culvert water level "
    "sensors at example locations. Click a sensor for its latest reading and the "
    "last 24 hours.",
}

LEGEND_TEMPLATE = """
{% macro html(this, kwargs) %}
<style>
.leaflet-control-layers { font: BOX_FONTpx Arial, sans-serif; line-height: 1.25; }
@media (min-width: OPEN_WIDTHpx) and (min-height: OPEN_HEIGHTpx) {
  .leaflet-control-layers-list { display: block !important; }
  .leaflet-control-layers-toggle { display: none !important; }
}
.map-legend { bottom: 20px; }
@media (max-width: NARROWpx) {
  .legend-extra { display: none; }
  .map-legend { bottom: NARROW_LEGEND_BOTTOMpx; }
}
</style>
<div class="map-legend" style="position: fixed; left: 20px; z-index: 9999; background: white;
     padding: 8px 12px; border: 1px solid #D0D3D4; border-radius: 6px;
     font: 12px Arial, sans-serif; line-height: 18px;">
ROWS
</div>
{% endmacro %}
"""


class TouchScroll(MacroElement):
    """
    On touch screens, one finger scrolls the page and two fingers move and zoom the map.

    Without it a phone user who swipes over the large map moves the map and cannot scroll
    past it. A map element is used because the map component only renders the map's own
    elements, not scripts added to the page.
    """

    _template = Template(
        "{% macro script(this, kwargs) %}"
        "if (L.Browser.mobile) { {{ this._parent.get_name() }}.dragging.disable(); }"
        "{% endmacro %}"
    )


def legend_row(colour: str, weight: int, label: str, dashed: bool) -> str:
    style = "dashed" if dashed else "solid"
    swatch = (
        f'<span style="display: inline-block; width: 26px; margin-right: 6px; '
        f'vertical-align: middle; border-top: {weight}px {style} {colour};"></span>'
    )
    return f"{swatch}{label}<br>"


def legend_dot(colour: str, label: str) -> str:
    dot = (
        f'<span style="display: inline-block; width: 10px; height: 10px; margin: 0 14px '
        f'0 8px; vertical-align: middle; border-radius: 50%; background: {colour};"></span>'
    )
    return f"{dot}{label}<br>"


def add_legend(fmap: folium.Map) -> None:
    """
    Static legend in the lower left corner, every colour appears once.

    On a narrow map (a phone) the legend shows only the priority colours, so the map
    stays visible. The layer box stays open when the map is large enough to hold it
    without hiding much (a laptop or bigger), and folds into its button otherwise.
    """
    rows = ["<b>Priority</b><br>"]
    for label, colour in config.PRIORITY_COLOURS.items():
        weight = config.PRIORITY_LINE_WEIGHTS[label]
        rows.append(legend_row(colour, weight, label, dashed=False))
    rows.append('<div class="legend-extra">')
    rows.append("<b>Extra layers</b> (switch on top right)<br>")
    weight = config.LAYER_LINE_WEIGHT
    layer_rows = [
        (config.REACH_WIRE_COLOUR, "Trees can hit the wires"),
        (config.REACH_TRACK_COLOUR, "Trees can fall on the track"),
        (config.ZONE_COLOURS[1], "Forest within 6 m"),
        (config.ZONE_COLOURS[2], "Forest 6-10 m"),
    ]
    for colour, label in layer_rows:
        rows.append(legend_row(colour, weight, label, dashed=True))
    rows.append(legend_dot(config.HOTSPOT_COLOUR, "Tree hotspot"))
    rows.append(legend_dot(config.FORECAST_POINT_COLOUR, "Forecast point"))
    rows.append(legend_dot(config.ASSET_COLOUR, "Level crossing or substation"))
    icons = " ".join(config.SENSOR_ICONS.values())
    rows.append(f"{icons} Sensor (simulated)<br>")
    rows.append("</div>")
    template = (
        LEGEND_TEMPLATE.replace("ROWS", "".join(rows))
        .replace("NARROW_LEGEND_BOTTOM", str(config.NARROW_LEGEND_BOTTOM_PX))
        .replace("NARROW", str(config.NARROW_MAX_WIDTH_PX))
        .replace("BOX_FONT", str(config.LAYER_BOX_FONT_PX))
        .replace("OPEN_WIDTH", str(config.LAYER_BOX_OPEN_MIN_WIDTH_PX))
        .replace("OPEN_HEIGHT", str(config.LAYER_BOX_OPEN_MIN_HEIGHT_PX))
    )
    legend = MacroElement()
    legend._template = Template(template)
    fmap.get_root().add_child(legend)


def style_from_properties(feature: dict) -> dict:
    """Folium style read from each feature's colour, weight, dash and optional opacity columns"""
    properties = feature["properties"]
    return {
        "color": properties["colour"],
        "weight": properties["weight"],
        "dashArray": properties["dash"],
        "opacity": properties.get("opacity", config.LINE_OPACITY),
    }


def add_line_layer(
    fmap: folium.Map,
    lines: gpd.GeoDataFrame,
    name: str,
    tooltip: dict[str, str],
    show: bool,
    with_casing: bool,
) -> None:
    """
    Add lines with colour, weight and dash columns as one switchable layer.

    The tooltip maps column names to labels. With casing, a slightly wider dark line is
    drawn underneath, so light colours stay visible on the basemap.
    """
    layer = folium.FeatureGroup(name=name, show=show)
    style_columns = ["colour", "weight", "dash"]
    if "opacity" in lines.columns:
        style_columns.append("opacity")
    if with_casing:
        casing = lines[["geometry"] + style_columns].copy()
        casing["colour"] = config.CASING_COLOUR
        casing["weight"] = lines["weight"] + config.CASING_EXTRA_WEIGHT
        casing["dash"] = None
        folium.GeoJson(casing, style_function=style_from_properties).add_to(layer)
    columns = list(tooltip) + style_columns + ["geometry"]
    folium.GeoJson(
        lines[columns],
        style_function=style_from_properties,
        tooltip=folium.GeoJsonTooltip(
            fields=list(tooltip), aliases=list(tooltip.values())
        ),
    ).add_to(layer)
    layer.add_to(fmap)


def add_point_layer(
    fmap: folium.Map, points: pd.DataFrame, name: str, colour: str
) -> None:
    """Add points with lat, lon and label columns as one switchable layer, hidden at start"""
    layer = folium.FeatureGroup(name=name, show=False)
    for point in points.to_dict("records"):
        folium.CircleMarker(
            location=[point["lat"], point["lon"]],
            radius=6,
            color=colour,
            fill=True,
            fill_opacity=0.8,
            tooltip=point["label"],
        ).add_to(layer)
    layer.add_to(fmap)


def coloured(lines: gpd.GeoDataFrame, colour: str) -> gpd.GeoDataFrame:
    lines = lines.copy()
    lines["colour"] = colour
    lines["weight"] = config.LAYER_LINE_WEIGHT
    lines["dash"] = config.LAYER_DASH
    return lines


def add_focus(fmap: folium.Map, focus_lines: gpd.GeoDataFrame, label: str) -> None:
    """Highlight one problem stretch, add a marker and zoom the map to it"""
    outline = focus_lines[["geometry"]].copy()
    outline["colour"] = config.FOCUS_OUTLINE_COLOUR
    outline["weight"] = config.PRIORITY_LINE_WEIGHTS["Act now"] + 6
    outline["dash"] = None
    highlight = outline.copy()
    highlight["colour"] = config.FOCUS_COLOUR
    highlight["weight"] = config.PRIORITY_LINE_WEIGHTS["Act now"]
    folium.GeoJson(outline, style_function=style_from_properties, control=False).add_to(
        fmap
    )
    folium.GeoJson(
        highlight, style_function=style_from_properties, control=False
    ).add_to(fmap)
    midpoint = focus_lines.geometry.iloc[len(focus_lines) // 2].interpolate(
        0.5, normalized=True
    )
    # an inline SVG pin, because the default Leaflet pin is an image that fails to load
    # inside the map frame on some phones
    pin_width, pin_height = config.FOCUS_PIN_SIZE_PX
    pin_html = (
        f'<svg width="{pin_width}" height="{pin_height}" viewBox="0 0 28 40">'
        '<path d="M14 1C7 1 1 6.6 1 13.5C1 23 14 39 14 39S27 23 27 13.5C27 6.6 21 1 14 1Z" '
        f'fill="{config.FOCUS_COLOUR}" stroke="{config.FOCUS_OUTLINE_COLOUR}" '
        'stroke-width="2"/><circle cx="14" cy="13.5" r="5" fill="white"/></svg>'
    )
    folium.Marker(
        [midpoint.y, midpoint.x],
        tooltip=label,
        icon=folium.DivIcon(
            html=pin_html,
            icon_size=(pin_width, pin_height),
            icon_anchor=(pin_width // 2, pin_height),
        ),
    ).add_to(fmap)
    min_lon, min_lat, max_lon, max_lat = focus_lines.total_bounds
    fmap.fit_bounds(
        [[min_lat, min_lon], [max_lat, max_lon]], max_zoom=config.FOCUS_ZOOM
    )


def sparkline_svg(values: list[float], threshold: float, colour: str) -> str:
    """
    Small inline SVG line chart of readings, with a dashed threshold line.

    The y range covers the readings and the threshold, so the line shows how close the
    readings came to it. Inline SVG keeps the map light, no chart library is loaded.
    """
    width = SPARKLINE_WIDTH_PX
    height = SPARKLINE_HEIGHT_PX
    low = min(min(values), threshold)
    high = max(max(values), threshold)
    span = high - low or 1.0

    def y_px(value: float) -> float:
        return round(height - (value - low) / span * height, 1)

    step = width / max(len(values) - 1, 1)
    points = " ".join(
        f"{round(index * step, 1)},{y_px(value)}" for index, value in enumerate(values)
    )
    threshold_y = y_px(threshold)
    return (
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        'style="overflow: visible">'
        f'<line x1="0" y1="{threshold_y}" x2="{width}" y2="{threshold_y}" '
        f'stroke="{config.BRAND_DARK_CHERRY}" stroke-dasharray="4 3" stroke-width="1"/>'
        f'<polyline points="{points}" fill="none" stroke="{colour}" '
        'stroke-width="2"/></svg>'
    )


def sensor_popup(sensor: dict, readings: pd.DataFrame, as_of: pd.Timestamp) -> str:
    """Popup HTML: place, latest reading, threshold and the last 24 h as a small chart"""
    sensor_type = sensor["sensor_type"]
    unit = sensor["unit"]
    threshold = sensor_threshold(sensor_type)
    title = config.SENSOR_TYPE_LABELS[sensor_type]
    lines = [f"<b>{title}</b>", str(sensor["location"])]
    known = readings_until(readings, as_of)
    own = known[known["sensor_id"] == sensor["sensor_id"]].sort_values("time")
    window_start = as_of - pd.Timedelta(hours=config.SENSOR_SPARKLINE_H)
    recent = own[own["time"] > window_start]
    if recent.empty:
        lines.append("No readings yet")
    else:
        latest = latest_readings(own, as_of).iloc[0]
        lines.append(
            f"Latest: <b>{latest['value']:.1f} {unit}</b> at {latest['time']:%A} {latest['time'].day} {latest['time']:%B, %H:%M}"
        )
        lines.append(f"Last {config.SENSOR_SPARKLINE_H} h:")
        lines.append(
            sparkline_svg(
                list(recent["value"]),
                threshold,
                config.SENSOR_LINE_COLOURS[sensor_type],
            )
        )
    threshold_note = "LHMT official criteria"
    if sensor_type in ("rail", "water"):
        threshold_note = "team assumption"
    lines.append(f"Alert level: {threshold:.0f} {unit} ({threshold_note})")
    if sensor["illustrative"]:
        lines.append("<i>Example location</i>")
    lines.append("<i>Simulated sensor data</i>")
    body = "<br>".join(lines)
    return f'<div style="font: 12px Arial, sans-serif; line-height: 1.4">{body}</div>'


def add_sensor_layer(
    fmap: folium.Map,
    sensors: pd.DataFrame,
    readings: pd.DataFrame,
    as_of: pd.Timestamp,
    name: str,
) -> None:
    """One marker per sensor with its type icon and a popup, shown at start"""
    layer = folium.FeatureGroup(name=name, show=True)
    size = SENSOR_ICON_SIZE_PX
    for sensor in sensors.to_dict("records"):
        icon_html = (
            f'<div style="width: {size}px; height: {size}px; line-height: {size}px; '
            f"text-align: center; font-size: {size * 0.6:.0f}px; background: white; "
            f'border: 2px solid {config.SENSOR_COLOUR}; border-radius: 50%;">'
            f"{config.SENSOR_ICONS[sensor['sensor_type']]}</div>"
        )
        folium.Marker(
            location=[sensor["lat"], sensor["lon"]],
            icon=folium.DivIcon(
                html=icon_html,
                icon_size=(size, size),
                icon_anchor=(size // 2, size // 2),
            ),
            tooltip=f"{config.SENSOR_TYPE_LABELS[sensor['sensor_type']]} (simulated): "
            f"{sensor['location']}",
            popup=folium.Popup(
                sensor_popup(sensor, readings, as_of), max_width=SENSOR_POPUP_WIDTH_PX
            ),
        ).add_to(layer)
    layer.add_to(fmap)


def risk_map(
    segments: gpd.GeoDataFrame,
    hotspots: pd.DataFrame,
    weather_points: pd.DataFrame,
    assets: gpd.GeoDataFrame,
    stations: Stations,
    focus: tuple[int, int, str] | None,
    sensors: pd.DataFrame | None = None,
    readings: pd.DataFrame | None = None,
    as_of: pd.Timestamp | None = None,
) -> folium.Map:
    """
    Map with one layer per risk view, the priority layer shown at start.

    With sensors, their readings and the snapshot time, a sensor layer is added that
    shows only readings up to that time.

    `segments` needs the columns place, priority, alerts and forest_zone next to the
    input columns, sorted by km with a default index. With focus (first and last segment
    position and a label), the map zooms to that stretch and highlights it.
    """
    # quarter zoom steps, so the whole line fills narrow maps too
    fmap = folium.Map(tiles=None, zoom_snap=config.MAP_ZOOM_STEP)
    # only the first basemap is shown at start, the others wait in the layer box
    for index, (name, tiles) in enumerate(config.BASEMAPS.items()):
        folium.TileLayer(tiles, name=name, show=index == 0).add_to(fmap)
    min_lon, min_lat, max_lon, max_lat = segments.total_bounds
    fmap.fit_bounds(
        [[min_lat, min_lon], [max_lat, max_lon]],
        padding=(config.MAP_PADDING_PX, config.MAP_PADDING_PX),
    )
    tooltip = {
        "place": "Place",
        "priority": "Priority",
        "alerts": "Alerts",
        "forest_zone": "Forest",
        "reach_wire_m": "Trees can hit the wires over (m)",
    }

    # the track itself, outside the layer box, so the line stays visible with every layer off
    track_line = segments[["place", "geometry"]].copy()
    track_line["colour"] = config.TRACK_COLOUR
    track_line["weight"] = config.TRACK_LINE_WEIGHT
    track_line["dash"] = None
    folium.GeoJson(
        track_line,
        style_function=style_from_properties,
        tooltip=folium.GeoJsonTooltip(fields=["place"], aliases=["Place"]),
        control=False,
    ).add_to(fmap)

    by_priority = segments.copy()
    by_priority["colour"] = by_priority["priority"].map(config.PRIORITY_COLOURS)
    by_priority["weight"] = by_priority["priority"].map(config.PRIORITY_LINE_WEIGHTS)
    by_priority["dash"] = None
    # Normal stretches stay transparent (still hoverable), the track line shows through
    by_priority["opacity"] = config.LINE_OPACITY
    by_priority.loc[by_priority["priority"] == "Normal", "opacity"] = 0.0
    add_line_layer(fmap, by_priority, LAYER_PRIORITY, tooltip, True, with_casing=True)

    wire = coloured(segments[segments["tree_can_reach_wire"]], config.REACH_WIRE_COLOUR)
    add_line_layer(fmap, wire, LAYER_REACH_WIRE, tooltip, False, with_casing=False)
    track = coloured(segments[segments["tree_can_reach"]], config.REACH_TRACK_COLOUR)
    add_line_layer(fmap, track, LAYER_REACH_TRACK, tooltip, False, with_casing=False)
    zones = coloured(segments[segments["worst_zone"] < 3], "")
    zones["colour"] = zones["worst_zone"].map(config.ZONE_COLOURS)
    add_line_layer(fmap, zones, LAYER_ZONES, tooltip, False, with_casing=False)

    hotspot_points = hotspots.copy()
    hotspot_points["label"] = [
        f"Hotspot {row['rank']}: {row['location']}. Trees up to "
        f"{row['max_tree_height_m']:.0f} m tall can hit the wires over {row['length_m']:.0f} m."
        for row in hotspot_points.to_dict("records")
    ]
    add_point_layer(fmap, hotspot_points, LAYER_HOTSPOTS, config.HOTSPOT_COLOUR)

    points = weather_points.copy()
    points["label"] = [
        f"Forecast point {point_label(stations, km)}"
        if stations
        else f"Forecast point near {name}"
        for km, name in zip(points["km_from_vilnius"], points["name"])
    ]
    add_point_layer(fmap, points, LAYER_POINTS, config.FORECAST_POINT_COLOUR)

    shown_assets = assets[
        assets["asset_type"].isin(["level_crossing", "traction_substation"])
    ]
    asset_points = pd.DataFrame(
        {
            "lat": shown_assets.geometry.y,
            "lon": shown_assets.geometry.x,
            "label": shown_assets["asset_type"].str.replace("_", " ").str.capitalize(),
        }
    )
    add_point_layer(fmap, asset_points, LAYER_ASSETS, config.ASSET_COLOUR)

    if sensors is not None and readings is not None and as_of is not None:
        add_sensor_layer(fmap, sensors, readings, as_of, LAYER_SENSORS)

    if focus is not None:
        first, last, label = focus
        add_focus(fmap, segments.iloc[first : last + 1], label)
    folium.LayerControl(collapsed=True).add_to(fmap)
    add_legend(fmap)
    TouchScroll().add_to(fmap)
    return fmap
