"""Streamlit dashboard: where on the line is the risk right now, and what to do about it"""

import folium
import geopandas as gpd
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
import streamlit as st
from streamlit_folium import st_folium

import config
from inspection import inspection_status
from loader import DashboardData, load_data
from priority import (
    HAZARD_LABELS,
    LEVEL_LABELS,
    PRIORITY_LABELS,
    PRIORITY_RULE,
    add_alert_priority,
    alert_table,
    consecutive_runs,
    segment_priority,
    stretch_labels,
)

TIME_FORMAT = "%d %b %Y %H:%M"


@st.cache_data
def cached_data() -> DashboardData:
    return load_data(config.DATA_DIR)


def style_from_properties(feature: dict) -> dict:
    """Folium style read from each feature's colour and weight columns"""
    properties = feature["properties"]
    return {
        "color": properties["colour"],
        "weight": properties["weight"],
        "opacity": 0.9,
    }


def add_line_layer(
    fmap: folium.Map,
    lines: gpd.GeoDataFrame,
    name: str,
    tooltip: dict[str, str],
    show: bool,
) -> None:
    """Add lines with colour and weight columns as one switchable layer, tooltip maps column to label"""
    layer = folium.FeatureGroup(name=name, show=show)
    columns = list(tooltip) + ["colour", "weight", "geometry"]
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


def alert_summary(prioritised_alerts: pd.DataFrame) -> pd.Series:
    """Short text per segment, e.g. "Wind gusts: Severe, from 34 h" """
    per_hazard = (
        prioritised_alerts.groupby(["segment_id", "hazard"])
        .agg(level=("level", "max"), lead_time_h=("lead_time_h", "min"))
        .reset_index()
    )
    per_hazard["text"] = [
        f"{HAZARD_LABELS[row['hazard']]}: {LEVEL_LABELS[row['level']]}, "
        f"from {round(row['lead_time_h'])} h"
        for row in per_hazard.to_dict("records")
    ]
    return per_hazard.groupby("segment_id")["text"].agg("; ".join)


def risk_map(data: DashboardData, segments: gpd.GeoDataFrame) -> folium.Map:
    fmap = folium.Map(tiles="OpenStreetMap")
    min_lon, min_lat, max_lon, max_lat = segments.total_bounds
    fmap.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]])
    tooltip = {
        "segment_id": "Segment",
        "nearest_station": "Nearest station",
        "priority": "Priority",
        "alerts": "Alerts",
        "worst_zone": "Forest zone",
        "reach_wire_m": "Trees reach wires (m)",
    }

    by_priority = segments.copy()
    by_priority["colour"] = by_priority["priority"].map(config.PRIORITY_COLOURS)
    by_priority["weight"] = by_priority["priority"].map(config.PRIORITY_LINE_WEIGHTS)
    add_line_layer(fmap, by_priority, "Priority", tooltip, show=True)

    wire = segments[segments["tree_can_reach_wire"]].copy()
    wire["colour"] = config.REACH_WIRE_COLOUR
    wire["weight"] = 6
    add_line_layer(fmap, wire, "Trees can reach the wires", tooltip, show=False)

    track = segments[segments["tree_can_reach"]].copy()
    track["colour"] = config.REACH_TRACK_COLOUR
    track["weight"] = 6
    add_line_layer(fmap, track, "Trees can reach the track", tooltip, show=False)

    zones = segments[segments["worst_zone"] < 3].copy()
    zones["colour"] = zones["worst_zone"].map(config.ZONE_COLOURS)
    zones["weight"] = 6
    add_line_layer(fmap, zones, "Forest zones 1 and 2", tooltip, show=False)

    hotspots = data.hotspots.copy()
    hotspots["label"] = [
        f"#{row['rank']} {row['location']}: trees reach the wires over {row['length_m']:.0f} m"
        f" ({row['segment_id']})"
        for row in hotspots.to_dict("records")
    ]
    add_point_layer(fmap, hotspots, "Tree hotspots", config.REACH_WIRE_COLOUR)

    points = data.weather_points.copy()
    points["label"] = points["point_id"] + ": " + points["name"]
    add_point_layer(fmap, points, "Forecast points", "#0173b2")

    assets = data.assets[
        data.assets["asset_type"].isin(["level_crossing", "traction_substation"])
    ]
    asset_points = pd.DataFrame(
        {
            "lat": assets.geometry.y,
            "lon": assets.geometry.x,
            "label": assets["asset_type"].str.replace("_", " ").str.capitalize(),
        }
    )
    add_point_layer(fmap, asset_points, "Level crossings and substations", "#000000")

    folium.LayerControl(collapsed=False).add_to(fmap)
    return fmap


def inspection_table(status: pd.DataFrame, segments: gpd.GeoDataFrame) -> pd.DataFrame:
    """Flagged segments grouped into stretches that share the same runs and event end"""
    flagged = status[status["inspect"]].copy()
    flagged["position"] = flagged.index
    rows = []
    for _, group in flagged.groupby(
        ["last_run", "next_run", "event_end"], dropna=False
    ):
        for first, last in consecutive_runs(sorted(group["position"])):
            place, segment_range = stretch_labels(segments, first, last)
            row = group[group["position"] == first].iloc[0]
            rows.append(
                {
                    "Place": place,
                    "Segments": segment_range,
                    "Weather event ends": row["event_end"],
                    "Last diagnostic run": row["last_run"].strftime(TIME_FORMAT),
                    "Days since last run": row["days_since_last_run"],
                    "Next diagnostic run": row["next_run"].strftime(TIME_FORMAT),
                }
            )
    return pd.DataFrame(rows)


def forecast_charts(data: DashboardData, point_id: str) -> None:
    """Air vs rail temperature and gusts for one forecast point, with the alert thresholds"""
    point = data.weather_points[data.weather_points["point_id"] == point_id].iloc[0]
    forecast = data.forecast[data.forecast["point_id"] == point_id]
    severe_gust_ms = config.GUST_SEVERE_INLAND_MS
    if point["area"] == "coastal":
        severe_gust_ms = config.GUST_SEVERE_COASTAL_MS
    palette = sns.color_palette("colorblind")

    temperatures = forecast.melt(
        id_vars="time", value_vars=["air_temp_c", "rail_temp_c"], var_name="series"
    )
    temperatures["series"] = temperatures["series"].map(
        {"air_temp_c": "Air", "rail_temp_c": "Rail (estimate)"}
    )
    left, right = st.columns(2)

    fig, ax = plt.subplots(figsize=(7, 3.5))
    sns.lineplot(
        data=temperatures, x="time", y="value", hue="series", palette=palette[:2], ax=ax
    )
    ax.axhline(
        config.HEAT_DAY_C,
        color=palette[3],
        linestyle="--",
        label="Heat day 30°C (LHMT)",
    )
    ax.axhline(
        config.RAIL_SPEED_LIMIT_C,
        color=palette[7],
        linestyle=":",
        label="Rail 50°C (team assumption)",
    )
    ax.set_xlabel("")
    ax.set_ylabel("Temperature (°C)")
    ax.set_title("Air and rail temperature")
    ax.xaxis.set_major_formatter(
        mdates.DateFormatter("%d %b %H:%M", tz=config.TIMEZONE)
    )
    ax.legend(fontsize="small")
    fig.autofmt_xdate()
    left.pyplot(fig)

    fig, ax = plt.subplots(figsize=(7, 3.5))
    sns.lineplot(
        data=forecast, x="time", y="gust_ms", color=palette[0], label="Gusts", ax=ax
    )
    ax.axhline(
        config.GUST_HAZARDOUS_MS,
        color=palette[1],
        linestyle="--",
        label="Hazardous (LHMT)",
    )
    ax.axhline(severe_gust_ms, color=palette[3], linestyle="--", label="Severe (LHMT)")
    ax.set_xlabel("")
    ax.set_ylabel("Wind gust (m/s)")
    ax.set_title("Wind gusts")
    ax.xaxis.set_major_formatter(
        mdates.DateFormatter("%d %b %H:%M", tz=config.TIMEZONE)
    )
    ax.legend(fontsize="small")
    fig.autofmt_xdate()
    right.pyplot(fig)


def main() -> None:
    st.set_page_config(page_title="Rail climate risk", layout="wide")
    data = cached_data()
    as_of = (
        data.alerts["forecast_run"].max()
        if len(data.alerts)
        else data.forecast["time"].min()
    )

    st.title("Rail climate risk: decision-support prototype")
    if data.is_demo:
        st.warning(
            "DEMO DATA. Everything on this screen is made up for testing, "
            "not a real forecast or measurement."
        )
    st.caption(
        f"Forecast run: {as_of.strftime(TIME_FORMAT)} ({config.TIMEZONE}). "
        "Sources: OpenStreetMap, Meta/WRI canopy height, Open-Meteo forecast, "
        "LHMT official criteria."
    )
    for note in data.notes:
        st.info(note)

    prioritised = add_alert_priority(data.alerts, data.segments)
    segments = data.segments.copy().reset_index(drop=True)
    segments["priority"] = segment_priority(segments["segment_id"], prioritised)
    segments["alerts"] = (
        segments["segment_id"].map(alert_summary(prioritised)).fillna("none")
    )

    st.header("Where is the risk?")
    columns = st.columns(5)
    counts = segments["priority"].value_counts()
    for column, label in zip(columns, PRIORITY_LABELS.values()):
        column.metric(f"{label} (segments)", int(counts.get(label, 0)))
    wire_range = data.sensitivity[data.sensitivity["layer"] == "reach_wire"]["reach_km"]
    columns[4].metric(
        "Trees can reach the wires",
        f"{wire_range.min():.0f}–{wire_range.max():.0f} km",
        help="Range over tree height and distance cut-offs",
    )
    st.caption(
        "One segment is 1 km of line. Tree results are a screening and need field checks. "
        "Zone 3 means outside the 10 m forest buffer, not safe."
    )

    st_folium(
        risk_map(data, segments),
        height=config.MAP_HEIGHT_PX,
        use_container_width=True,
        returned_objects=[],
    )
    st.caption(
        "Line colour by priority: Act now = red-orange (thickest), Prepare = yellow, "
        "Watch = blue, Normal = grey (thinnest). Hover a segment for details. "
        "Use the layer box on the map for tree reach, forest zones, hotspots, "
        "forecast points and assets."
    )
    with st.expander("How priority is set"):
        st.table(pd.DataFrame(PRIORITY_RULE, columns=["Priority", "Rule"]))

    st.header("What should we do?")
    actions = alert_table(prioritised, segments)
    if actions.empty:
        st.write("No alerts in the current forecast.")
    else:
        st.dataframe(actions, hide_index=True, width="stretch")

    st.header("Inspection before the next diagnostic run")
    st.caption(
        f"The diagnostic train runs about every {config.DIAGNOSTIC_INTERVAL_DAYS} days "
        "(stated assumption). A segment is listed when a weather alert hits it after its "
        f"last run and the next run is more than {config.INSPECTION_MARGIN_DAYS} days "
        "after the event."
    )
    status = inspection_status(
        segments,
        data.diagnostic_runs,
        data.alerts,
        as_of,
        config.DIAGNOSTIC_INTERVAL_DAYS,
        config.INSPECTION_MARGIN_DAYS,
    )
    to_inspect = inspection_table(status, segments)
    if to_inspect.empty:
        st.write("No segments need an extra inspection.")
    else:
        st.dataframe(to_inspect, hide_index=True, width="stretch")
    with st.expander("Diagnostic run log"):
        st.dataframe(data.diagnostic_runs, hide_index=True, width="stretch")

    st.header("Forecast at one point")
    points = data.weather_points
    labels = {
        row[
            "point_id"
        ]: f"{row['point_id']}: near {row['name']} (km {row['km_from_vilnius']:.0f})"
        for row in points.to_dict("records")
    }
    most_alerts = data.alerts["point_id"].value_counts()
    default_point = (
        most_alerts.index[0] if len(most_alerts) else points["point_id"].iloc[0]
    )
    point_ids = list(points["point_id"])
    selected = st.selectbox(
        "Forecast point",
        point_ids,
        index=point_ids.index(default_point),
        format_func=labels.__getitem__,
    )
    forecast_charts(data, str(selected))


main()
