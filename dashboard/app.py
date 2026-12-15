"""Streamlit dashboard: where on the line is the risk right now, and what to do about it"""

from operator import itemgetter

import geopandas as gpd
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import config
from charts import (
    add_now_line,
    chart_hours,
    forecast_window,
    gust_chart,
    rain_chart,
    temperature_chart,
)
from inspection import inspection_status, run_log_is_out_of_date
from labels import data_details, data_label
from loader import DashboardData, load_data
from map_view import LAYER_EXPLANATIONS, risk_map
from places import (
    Stations,
    point_label,
    position_name,
    range_label,
    stations_from_table,
    stretch,
)
from priority import (
    HAZARD_LABELS,
    LEVEL_LABELS,
    PRIORITY_LABELS,
    PRIORITY_RULE,
    add_alert_priority,
    alert_table,
    combined_confirmation,
    consecutive_runs,
    segment_priority,
)
from sensors import alerts_at

# the weekday helps plan crews and train runs, the month is written out to avoid misreading
DAY_FORMAT = "%A %d %B"
TIME_FORMAT = "%A %d %B, %H:%M"
DATE_TIME_YEAR_FORMAT = "%A %d %B %Y, %H:%M"
ZONE_TEXT = {
    1: "within 6 m of the track",
    2: "6-10 m from the track",
    3: "more than 10 m from the track",
}
CARD_COLUMNS = 2


def date_text(time: pd.Timestamp, pattern: str) -> str:
    """
    Date in the given strftime pattern, with the day without a leading zero ("1 July").

    The day number is filled in by hand, because the strftime flag for it differs between
    Linux and Windows.
    """
    return time.strftime(pattern.replace("%d", str(time.day)))


OVERVIEW_TOP_ACTIONS = 4
TABS_KEY = "main_tabs"
METRICS_KEY = "metrics"
MAP_KEY = "overview_map"
LAYER_HINT_KEY = "layer_hint"
SCROLL_TO_MAP_KEY = "scroll_to_map"
# brings the map into view after "Show on map", the delay lets the tab switch finish
SCROLL_TO_MAP_SCRIPT = (
    "<script>setTimeout(function () {"
    f" var map = document.querySelector('.st-key-{MAP_KEY}');"
    " if (map) { map.scrollIntoView({behavior: 'smooth', block: 'start'}); }"
    " }, 300);</script>"
)
OVERVIEW_TAB = "Overview"
# spinner text while a tab is built, Streamlit shows it only after 0.5 s
LOADING_TEXT = "Loading..."
OSM_LINK = "https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=16/{lat}/{lon}"


@st.cache_data(show_spinner="Loading the data...")
def cached_data(folder: str) -> DashboardData:
    """Input files of one scenario, read once per server, because they never change while it runs"""
    return load_data(config.DATA_DIR / folder)


def forecast_time(data: DashboardData) -> pd.Timestamp:
    """Forecast run of the alerts, or the first forecast hour when there are no alerts"""
    if len(data.alerts):
        return data.alerts["forecast_run"].max()
    return data.forecast["time"].min()


def snapshot_time(folder: str, snapshot: str, data: DashboardData) -> pd.Timestamp:
    """ "Now" of the chosen snapshot, the forecast run for scenarios without snapshots"""
    times = config.SNAPSHOTS.get(folder)
    if times is None:
        return forecast_time(data)
    return pd.Timestamp(times[snapshot]).tz_convert(config.TIMEZONE)


@st.cache_data(show_spinner=False)
def known_alerts(folder: str, snapshot: str) -> pd.DataFrame:
    """Forecast alerts plus sensor alerts and sensor checks as known at the snapshot"""
    data = cached_data(folder)
    return alerts_at(
        data.alerts,
        data.sensors,
        data.sensor_readings,
        data.weather_points,
        snapshot_time(folder, snapshot, data),
    )


@st.cache_data(show_spinner="Loading the data...")
def prepared_tables(
    folder: str, snapshot: str
) -> tuple[gpd.GeoDataFrame, pd.DataFrame]:
    """Segments with priority, alerts and place, and the grouped action table"""
    data = cached_data(folder)
    stations = stations_from_table(data.stations)
    prioritised = add_alert_priority(known_alerts(folder, snapshot), data.segments)
    segments = data.segments.copy().reset_index(drop=True)
    segments["priority"] = segment_priority(segments["segment_id"], prioritised)
    segments["alerts"] = (
        segments["segment_id"].map(alert_summary(prioritised)).fillna("none")
    )
    segments["place"] = segment_places(segments, stations)
    segments["forest_zone"] = segments["worst_zone"].map(ZONE_TEXT)
    actions = alert_table(prioritised, segments, stations)
    if len(actions):
        as_of = snapshot_time(folder, snapshot, data)
        actions["Timing"] = [timing_text(start, as_of) for start in actions["Starts"]]
    return segments, actions


@st.cache_data(show_spinner=False)
def inspection_table(folder: str, snapshot: str) -> pd.DataFrame:
    data = cached_data(folder)
    segments, _ = prepared_tables(folder, snapshot)
    return inspection_status(
        segments,
        data.diagnostic_runs,
        known_alerts(folder, snapshot),
        snapshot_time(folder, snapshot, data),
        config.DIAGNOSTIC_INTERVAL_DAYS,
        config.INSPECTION_MARGIN_DAYS,
    )


def timing_text(start: pd.Timestamp, as_of: pd.Timestamp) -> str:
    """Start relative to now, e.g. "in 34 h" or "started 5 h ago" """
    hours = round((start - as_of) / pd.Timedelta(hours=1))
    if hours > 0:
        return f"in {hours} h"
    if hours == 0:
        return "starts now"
    return f"started {-hours} h ago"


def alert_summary(prioritised_alerts: pd.DataFrame) -> pd.Series:
    """Short text per segment, e.g. "Wind gusts: Severe, from Tue 21 Jul, 15:00 (confirmed by sensor)" """
    alerts = prioritised_alerts.copy()
    alerts["start"] = alerts["forecast_run"] + pd.to_timedelta(
        alerts["lead_time_h"], unit="h"
    )
    per_hazard = (
        alerts.groupby(["segment_id", "hazard"])
        .agg(
            level=("level", "max"),
            start=("start", "min"),
            confirmation=("confirmation", combined_confirmation),
        )
        .reset_index()
    )
    texts = []
    for row in per_hazard.to_dict("records"):
        text = (
            f"{HAZARD_LABELS[row['hazard']]}: {LEVEL_LABELS[row['level']]}, "
            f"from {date_text(row['start'], TIME_FORMAT)}"
        )
        if row["confirmation"]:
            text += f" ({row['confirmation']})"
        texts.append(text)
    per_hazard["text"] = texts
    return per_hazard.groupby("segment_id")["text"].agg(" | ".join)


def segment_places(segments: pd.DataFrame, stations: Stations) -> list[str]:
    if not stations:
        return [f"near {name}" for name in segments["nearest_station"]]
    return [
        range_label(stations, start, end)
        for start, end in zip(segments["km_start"], segments["km_end"])
    ]


def km_range_text(low_km: float, high_km: float) -> str:
    """Range with one decimal, or two when one decimal would show the same number twice"""
    low_text = f"{low_km:.1f}"
    high_text = f"{high_km:.1f}"
    if low_text == high_text:
        low_text = f"{low_km:.2f}"
        high_text = f"{high_km:.2f}"
    return f"{low_text}-{high_text} km"


def capitalised(text: str) -> str:
    return text[0].upper() + text[1:]


def show_on_map(first: int, last: int, label: str) -> None:
    """Button callback: zoom the overview map to one stretch and open the overview tab"""
    st.session_state["focus"] = (first, last, label)
    st.session_state[SCROLL_TO_MAP_KEY] = True
    st.session_state[TABS_KEY] = OVERVIEW_TAB


def clear_focus() -> None:
    st.session_state["focus"] = None


def is_long_stretch(length_km: float) -> bool:
    """True when one midpoint says nothing useful about where the stretch is"""
    return length_km > config.MAX_STRETCH_KM_FOR_POINT


def length_text(length_km: float, lat: float, lon: float) -> str:
    if is_long_stretch(length_km):
        return f"{length_km} km of line"
    return f"{length_km} km of line around {lat}, {lon}"


def location_buttons(
    key: str,
    first: int,
    last: int,
    label: str,
    length_km: float,
    lat: float,
    lon: float,
) -> None:
    """Show on map, plus an OpenStreetMap link to the midpoint unless the stretch is long"""
    left, right = st.columns(2)
    left.button(
        "Show on map",
        key=key,
        on_click=show_on_map,
        args=(first, last, label),
        width="stretch",
    )
    if not is_long_stretch(length_km):
        right.link_button(
            "Open in OpenStreetMap", OSM_LINK.format(lat=lat, lon=lon), width="stretch"
        )


def action_card(action: dict, key_prefix: str) -> None:
    priority = action["Priority"]
    with st.container(border=True):
        st.badge(priority, color=config.PRIORITY_BADGE_COLOURS[priority])
        st.markdown(
            f"**{action['Hazard']} ({action['Level'].lower()})**  \n"
            f"{capitalised(action['Place'])}"
        )
        st.write(action["Suggested action"])
        if action["Sensor check"]:
            st.markdown(f"Sensor: **{action['Sensor check']}** (simulated sensor data)")
        if action["Source"] != "Forecast":
            st.markdown("Raised by a sensor (simulated sensor data)")
        st.caption(
            f"Starts {date_text(action['Starts'], TIME_FORMAT)} ({action['Timing']}), "
            f"until {date_text(action['Until'], DAY_FORMAT)}. "
            f"{length_text(action['Length (km)'], action['Lat'], action['Lon'])}."
        )
        label = f"{action['Hazard']} ({action['Level'].lower()}): {action['Place']}"
        location_buttons(
            f"{key_prefix}-{action['Ref']}-{action['Hazard']}-{action['Level']}",
            action["first_position"],
            action["last_position"],
            label,
            action["Length (km)"],
            action["Lat"],
            action["Lon"],
        )


def card_grid(items: list[dict], draw_card, key_prefix: str) -> None:
    """Draw cards in rows of CARD_COLUMNS"""
    for start in range(0, len(items), CARD_COLUMNS):
        columns = st.columns(CARD_COLUMNS)
        for column, item in zip(columns, items[start : start + CARD_COLUMNS]):
            with column:
                draw_card(item, key_prefix)


def priority_cell_style(cell: object) -> str:
    """CSS for the priority cell of the full action table"""
    priority = str(cell)
    colour = config.PRIORITY_COLOURS.get(priority, config.BRAND_GREY)
    text = "white" if priority in ("Act now", "Normal") else "black"
    return f"background-color: {colour}; color: {text}; font-weight: bold"


def inspection_items(
    status: pd.DataFrame, segments: pd.DataFrame, stations: Stations
) -> list[dict]:
    """Flagged segments grouped into stretches that share the same runs and event end"""
    flagged = status[status["inspect"]].copy()
    flagged["position"] = flagged.index
    items = []
    for _, group in flagged.groupby(
        ["last_run", "next_run", "event_end"], dropna=False
    ):
        for first, last in consecutive_runs(sorted(group["position"])):
            row = group[group["position"] == first].iloc[0]
            where = stretch(segments, first, last, stations)
            items.append(
                {
                    "place": where.place,
                    "ref": where.ref,
                    "lat": where.lat,
                    "lon": where.lon,
                    "length_km": last - first + 1,
                    "first": first,
                    "last": last,
                    "event_end": row["event_end"],
                    "last_run": row["last_run"],
                    "days_since": row["days_since_last_run"],
                    "next_run": row["next_run"],
                }
            )
    return sorted(items, key=itemgetter("event_end"))


def inspection_card(item: dict, key_prefix: str) -> None:
    gap_days = (item["next_run"].date() - item["event_end"]).days
    with st.container(border=True):
        st.badge("Inspect", color="red")
        st.markdown(f"**{capitalised(item['place'])}**")
        st.write(
            f"Bad weather until {date_text(item['event_end'], DAY_FORMAT)}. The next diagnostic "
            f"run is {gap_days} days later, so check this stretch soon after the event."
        )
        st.caption(
            f"Last run {date_text(item['last_run'], DAY_FORMAT)} ({item['days_since']} days "
            f"before now), next run {date_text(item['next_run'], DAY_FORMAT)}. "
            f"{length_text(item['length_km'], item['lat'], item['lon'])}."
        )
        location_buttons(
            f"{key_prefix}-{item['ref']}",
            item["first"],
            item["last"],
            f"Inspect: {item['place']}",
            item["length_km"],
            item["lat"],
            item["lon"],
        )


def run_log_table(
    runs: pd.DataFrame, stations: Stations, route_km: float
) -> pd.DataFrame:
    """Diagnostic runs in plain words, newest first"""
    rows = []
    for run in runs.sort_values("start_time", ascending=False).to_dict("records"):
        covered = "Whole line"
        part_only = run["km_end"] < route_km - 1 or run["km_start"] > 1
        if part_only and stations:
            covered = (
                f"From {position_name(stations, run['km_start'])} "
                f"to {position_name(stations, run['km_end'])} (part of the line)"
            )
        rows.append(
            {
                "Date": date_text(run["start_time"], DAY_FORMAT),
                "Status": str(run["status"]).capitalize(),
                "Stretch covered": covered,
                "Time": f"{run['start_time']:%H:%M} to {run['end_time']:%H:%M}",
            }
        )
    return pd.DataFrame(rows)


def overview_tab(
    data: DashboardData,
    segments: gpd.GeoDataFrame,
    actions: pd.DataFrame,
    stations: Stations,
    as_of: pd.Timestamp,
    map_key: str,
) -> None:
    map_column, actions_column = st.columns([2, 1])
    with map_column:
        focus = st.session_state.get("focus")
        if focus is not None:
            info, reset = st.columns([3, 1])
            info.markdown(f"Showing **{focus[2]}**")
            reset.button("Show whole line", on_click=clear_focus, width="stretch")
        fmap = risk_map(
            segments,
            data.hotspots,
            data.weather_points,
            data.assets,
            stations,
            focus,
            data.sensors,
            data.sensor_readings,
            as_of,
        )
        # a new key per focus and snapshot redraws the map, so it zooms to the chosen
        # stretch and shows the sensor readings of that moment
        with st.container(key=MAP_KEY):
            st_folium(
                fmap,
                key=f"map-{map_key}-{focus}",
                height=config.MAP_HEIGHT_PX,
                use_container_width=True,
                returned_objects=[],
            )
        if st.session_state.pop(SCROLL_TO_MAP_KEY, False):
            st.html(SCROLL_TO_MAP_SCRIPT, unsafe_allow_javascript=True)
        # phones fold the layer box into an icon, so say where it is
        with st.container(key=LAYER_HINT_KEY):
            st.caption(
                "Tap the layers icon at the top right of the map to show or hide "
                "layers. Use two fingers to move the map."
            )
        with st.expander("What the map layers mean"):
            for name, explanation in LAYER_EXPLANATIONS.items():
                st.markdown(f"**{name}**: {explanation}")
    with actions_column:
        st.subheader("Most urgent")
        urgent = pd.DataFrame()
        if len(actions):
            urgent = actions[actions["Priority"] == "Act now"]
            if urgent.empty:
                urgent = actions[actions["Priority"] == "Prepare"]
                if not urgent.empty:
                    st.caption("Nothing needs action now. Next most urgent: Prepare.")
        if urgent.empty:
            st.write("Nothing needs action now.")
        for action in urgent.head(OVERVIEW_TOP_ACTIONS).to_dict("records"):
            action_card(action, "overview")
        if len(urgent) > OVERVIEW_TOP_ACTIONS:
            st.caption(f"{len(urgent) - OVERVIEW_TOP_ACTIONS} more in the Actions tab.")


def actions_tab(actions: pd.DataFrame) -> None:
    if actions.empty:
        st.write("No alerts in the current forecast.")
        return
    shown = st.pills(
        "Show",
        ["Act now", "Prepare", "Watch"],
        selection_mode="multi",
        default=["Act now", "Prepare"],
    )
    not_confirmed = actions[
        (actions["Sensor check"] == config.NOT_CONFIRMED)
        & (actions["Priority"] == "Normal")
    ]
    for action in not_confirmed.to_dict("records"):
        st.info(
            f"**{action['Hazard']} alert not confirmed by sensor**, "
            f"{action['Place']}. {action['Suggested action']}. Shown as Normal, see the "
            "table below (simulated sensor data)."
        )
    selected = actions[actions["Priority"].isin(shown)]
    caption = f"{len(selected)} stretches, most urgent first."
    if len(selected) > config.MAX_ACTION_CARDS:
        caption += (
            f" The first {config.MAX_ACTION_CARDS} are shown as cards, all are in the "
            "table below."
        )
    st.caption(caption)
    card_grid(
        selected.head(config.MAX_ACTION_CARDS).to_dict("records"),
        action_card,
        "actions",
    )
    with st.expander("All alerts as a table"):
        table = actions.drop(
            columns=["Ref", "Lat", "Lon", "first_position", "last_position"]
        )
        st.dataframe(
            table.style.map(priority_cell_style, subset=["Priority"]),
            hide_index=True,
            width="stretch",
            column_config={
                "Starts": st.column_config.DatetimeColumn(format="dddd D MMMM, HH:mm"),
                "Until": st.column_config.DateColumn(format="dddd D MMMM"),
            },
        )


def inspection_tab(
    data: DashboardData,
    segments: gpd.GeoDataFrame,
    stations: Stations,
    status: pd.DataFrame,
    as_of: pd.Timestamp,
) -> None:
    if data.is_demo_run_log:
        st.warning(
            "**DEMO DATA:** the diagnostic run log is made up, so this list is an example."
        )
    st.caption(
        f"The diagnostic train runs about every {config.DIAGNOSTIC_INTERVAL_DAYS} days "
        "(stated assumption). A stretch is listed when bad weather hits it after its last "
        f"run and the next run is more than {config.INSPECTION_MARGIN_DAYS} days after "
        "the event."
    )
    if run_log_is_out_of_date(
        data.diagnostic_runs, as_of, config.DIAGNOSTIC_INTERVAL_DAYS
    ):
        st.warning(
            f"The diagnostic run log has no run in the {config.DIAGNOSTIC_INTERVAL_DAYS} "
            "days before this forecast, so the list below is not meaningful until the "
            "log is updated."
        )
    items = inspection_items(status, segments, stations)
    if not items:
        st.write("No stretch needs an extra inspection.")
    card_grid(items, inspection_card, "inspection")
    with st.expander("Diagnostic run log"):
        route_km = float(segments["km_end"].max())
        st.dataframe(
            run_log_table(data.diagnostic_runs, stations, route_km),
            hide_index=True,
            width="stretch",
        )


def forecast_tab(
    data: DashboardData,
    stations: Stations,
    forecast_run: pd.Timestamp,
    as_of: pd.Timestamp,
) -> None:
    points = data.weather_points
    labels = {}
    for row in points.to_dict("records"):
        place = f"near {row['name']}"
        if stations:
            place = point_label(stations, row["km_from_vilnius"])
        labels[row["point_id"]] = capitalised(place)
    most_alerts = data.alerts["point_id"].value_counts()
    point_ids = list(points["point_id"])
    default_point = most_alerts.index[0] if len(most_alerts) else point_ids[0]
    selected = str(
        st.selectbox(
            "Forecast point",
            point_ids,
            index=point_ids.index(default_point),
            format_func=labels.__getitem__,
            # no typing, so phones show a plain list instead of the keyboard
            filter_mode=None,
        )
    )
    point = points[points["point_id"] == selected].iloc[0]
    point_forecast = data.forecast[data.forecast["point_id"] == selected]
    hours = chart_hours(
        forecast_run, as_of, config.FORECAST_WINDOW_H, config.FORECAST_AHEAD_OF_NOW_H
    )
    forecast = forecast_window(point_forecast, forecast_run, hours)
    severe_gust_ms = config.GUST_SEVERE_INLAND_MS
    if point["area"] == "coastal":
        severe_gust_ms = config.GUST_SEVERE_COASTAL_MS

    title_prefix = ""
    if data.is_simulated_weather:
        title_prefix = "SIMULATED: "

    plot_config = {"displaylogo": False}
    left, right = st.columns(2)
    left.plotly_chart(
        add_now_line(temperature_chart(forecast, title_prefix), forecast_run, as_of),
        config=plot_config,
    )
    right.plotly_chart(
        add_now_line(
            gust_chart(forecast, severe_gust_ms, title_prefix), forecast_run, as_of
        ),
        config=plot_config,
    )
    if forecast["precip_mm"].sum() > 0:
        st.plotly_chart(
            add_now_line(rain_chart(forecast, title_prefix), forecast_run, as_of),
            config=plot_config,
        )
    else:
        st.caption("No rain in the forecast at this point.")
    st.caption(
        "Rail temperature is a model estimate, not a measurement. The charts show the "
        f"forecast made {date_text(forecast_run, DATE_TIME_YEAR_FORMAT)}, so they are the "
        "same in every moment. The dotted line is now, the grey part has already happened."
    )


def about_tab() -> None:
    st.subheader("How priority is set")
    rule = pd.DataFrame(PRIORITY_RULE, columns=["Priority", "Rule"]).set_index(
        "Priority"
    )
    st.table(rule)
    st.write(
        "A stretch takes the most urgent priority of its alerts. Trees that can hit the "
        "wires count more than the distance to mapped forest, because many risky trees "
        "stand in tree belts "
        "that are not mapped as forest."
    )
    st.subheader("Assumptions and limits")
    st.markdown(
        "- Weather thresholds are LHMT official criteria.\n"
        f"- The {config.RAIL_SPEED_LIMIT_C:.0f}°C rail rule is a team assumption.\n"
        "- The diagnostic train interval of about two weeks is a stated assumption.\n"
        "- Tree results are a screening and need field checks. Forest more than 10 m from "
        "the track does not mean safe.\n"
        "- Rail temperature and tree reach are estimates, not measurements."
    )
    st.subheader("Sensors (simulated)")
    st.markdown(
        "All sensor readings are simulated sensor data, made from the forecast. No real "
        "hardware is connected. In the two real replays they follow what really "
        "happened, in the simulated storm they follow the forecast.\n"
        "- **Weather stations** at two tree hotspots check forecast wind alerts on their "
        f"stretch: {config.CONFIRMED}, {config.NOT_CONFIRMED} or {config.NOT_YET_MEASURED}. "
        "The priority stays the same.\n"
        "- **Rail temperature sensors** check forecast rail alerts the same way. A rail "
        "alert the sensor did not confirm is shown as Normal. A sensor reading of "
        f"{config.RAIL_SPEED_LIMIT_C:.0f}°C or more on a day without a forecast rail alert "
        "raises a sensor alert.\n"
        "- **Culvert water level sensors** raise their own alerts: "
        f"{config.WATER_HAZARDOUS_PCT:.0f} % of the culvert height is hazardous, "
        f"{config.WATER_SEVERE_PCT:.0f} % is severe (team assumption). The culvert "
        "locations are examples.\n"
        "- A sensor only knows readings up to now, the time of the chosen moment."
    )
    st.subheader("Data sources")
    st.markdown(
        "OpenStreetMap (track, forest, crossings), Meta/WRI canopy height (trees), "
        "Open-Meteo (forecast), LHMT (alert criteria)."
    )


def page_style() -> str:
    """
    CSS for what the theme cannot set: larger bold tab labels, and on phones a smaller
    title, tabs and metric values with the metrics in a 2x2 grid, so the first screen is
    not only headers. Less empty space above and below the page than Streamlit's default,
    and the map layer hint only on phones, where the layer box is folded into an icon.
    """
    return (
        "<style>"
        '[role="tablist"] {'
        f" gap: {config.TAB_GAP_REM}rem;"
        f" border-bottom: 2px solid {config.TAB_UNDERLINE_COLOUR};"
        " }"
        '[data-testid="stTab"] p {'
        f" font-size: {config.TAB_FONT_SIZE_REM}rem;"
        f" font-weight: {config.TAB_FONT_WEIGHT};"
        " }"
        '[data-testid="stMainBlockContainer"] {'
        f" padding-top: {config.PAGE_PADDING_TOP_REM}rem;"
        f" padding-bottom: {config.PAGE_PADDING_BOTTOM_REM}rem; }}"
        f"@media (min-width: {config.NARROW_MAX_WIDTH_PX + 1}px) {{"
        f" .st-key-{LAYER_HINT_KEY} {{ display: none; }} }}"
        f"@media (max-width: {config.NARROW_MAX_WIDTH_PX}px) {{"
        f" h1 {{ font-size: {config.NARROW_TITLE_SIZE_REM}rem !important; }}"
        f' [role="tablist"] {{ gap: {config.NARROW_TAB_GAP_REM}rem; }}'
        f' [data-testid="stTab"] p {{ font-size: {config.NARROW_TAB_FONT_SIZE_REM}rem; }}'
        ' [data-testid="stMetricValue"] {'
        f" font-size: {config.NARROW_METRIC_VALUE_SIZE_REM}rem; }}"
        f' .st-key-{METRICS_KEY} [data-testid="stHorizontalBlock"] {{'
        " flex-direction: row; flex-wrap: wrap; }"
        f' .st-key-{METRICS_KEY} [data-testid="stColumn"] {{'
        " min-width: calc(50% - 1rem) !important; flex: 1 1 calc(50% - 1rem) !important; }"
        f' .st-key-{METRICS_KEY} [data-testid="stColumn"]:last-child {{'
        " flex-basis: 100% !important; }"
        " }"
        "</style>"
    )


def show_data_label(data: DashboardData, folder: str) -> None:
    """One short box naming every made-up, simulated or replayed part, details folded"""
    has_simulated_sensors = data.sensors is not None and data.is_simulated_sensors
    replay_title = None
    if data.replay_text:
        replay_title = config.REPLAY_TITLES.get(folder, data.replay_text)
    label = data_label(
        data.is_demo, data.is_simulated_weather, replay_title, has_simulated_sensors
    )
    if label is None:
        return
    text = f"**{label.labels}.** {label.summary}"
    if label.is_made_up:
        st.warning(text)
    else:
        st.info(text)
    with st.expander("About this data"):
        for detail in data_details(
            data.is_demo,
            data.is_simulated_weather,
            data.replay_text,
            has_simulated_sensors,
        ):
            st.markdown(detail)


def main() -> None:
    st.set_page_config(
        page_title="Vilnius-Klaipėda weather risk", page_icon="🚆", layout="wide"
    )
    st.html(page_style())
    st.title("Weather risk on the Vilnius-Klaipėda railway")
    # side by side on wide screens, phones stack the columns
    scenario_column, moment_column = st.columns(config.SWITCH_COLUMN_WIDTHS)
    scenario = scenario_column.pills(
        "Scenario",
        list(config.SCENARIOS),
        wrap=True,
        default=next(iter(config.SCENARIOS)),
        key="scenario",
        on_change=clear_focus,
    )
    if scenario is None:
        scenario = next(iter(config.SCENARIOS))
    folder = config.SCENARIOS[scenario]
    data = cached_data(folder)
    stations = stations_from_table(data.stations)
    snapshot = moment_column.pills(
        "Moment of the event",
        config.SNAPSHOT_LABELS,
        wrap=True,
        default=config.SNAPSHOT_LABELS[0],
        key="snapshot",
        on_change=clear_focus,
        help="The same event at three times. Before: the forecast warns a day or two "
        "ahead. During: the sensors confirm or reject the forecast alerts. After: the "
        "Inspection tab flags the stretches hit since the last diagnostic train. The "
        "forecast itself stays the same, only now moves.",
    )
    if snapshot is None:
        snapshot = config.SNAPSHOT_LABELS[0]
    forecast_run = forecast_time(data)
    as_of = snapshot_time(folder, snapshot, data)

    now_text = f"Now: {date_text(as_of, DATE_TIME_YEAR_FORMAT)}"
    if as_of == forecast_run:
        now_text += ", the forecast has just arrived."
    else:
        now_text += f". Forecast made {date_text(forecast_run, DATE_TIME_YEAR_FORMAT)}."
    st.caption(f"**{config.SNAPSHOT_HINTS[snapshot]}**  \n{now_text}")
    show_data_label(data, folder)
    for note in data.notes:
        st.info(note)

    segments, actions = prepared_tables(folder, snapshot)

    # the key gives the row a CSS class, so phones can show it as a 2x2 grid
    with st.container(key=METRICS_KEY):
        columns = st.columns(config.METRIC_COLUMN_WIDTHS)
    counts = segments["priority"].value_counts()
    for column, label in zip(columns, PRIORITY_LABELS.values()):
        column.metric(label, f"{int(counts.get(label, 0))} km", border=True)
    wire_range = data.sensitivity[
        data.sensitivity["layer"] == config.SENSITIVITY_WIRE_LAYER
    ]["reach_km"]
    columns[4].metric(
        "Trees can hit the wires",
        km_range_text(wire_range.min(), wire_range.max()),
        help="Screening result from the tree data, the same in every scenario. The range "
        "comes from different tree height and distance cut-offs. Needs field checks.",
        border=True,
    )

    overview, actions_view, inspection, forecast, about = st.tabs(
        [OVERVIEW_TAB, "Actions", "Inspection", "Forecast", "About"],
        key=TABS_KEY,
        on_change="rerun",
    )
    # only the open tab is built, so a tab switch does not redraw the map
    if overview.open:
        with overview, st.spinner(LOADING_TEXT):
            overview_tab(
                data, segments, actions, stations, as_of, f"{folder}-{snapshot}"
            )
    if actions_view.open:
        with actions_view, st.spinner(LOADING_TEXT):
            actions_tab(actions)
    if inspection.open:
        with inspection, st.spinner(LOADING_TEXT):
            inspection_tab(
                data, segments, stations, inspection_table(folder, snapshot), as_of
            )
    if forecast.open:
        with forecast, st.spinner(LOADING_TEXT):
            forecast_tab(data, stations, forecast_run, as_of)
    if about.open:
        with about, st.spinner(LOADING_TEXT):
            about_tab()
    st.divider()
    st.caption(
        "Student prototype, not an official product of the railway operator. "
        f"Open source: [code on GitHub]({config.REPO_URL})"
    )


main()
