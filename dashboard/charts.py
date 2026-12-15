"""Interactive forecast charts for one forecast point, with the alert thresholds"""

import pandas as pd
import plotly.graph_objects as go

import config

CHART_HEIGHT_PX = 360
# rolling window of the heavy rain criterion
RAIN_WINDOW_H = 12


def base_layout(fig: go.Figure, title: str, y_title: str) -> go.Figure:
    fig.update_layout(
        title=title,
        yaxis_title=y_title,
        height=CHART_HEIGHT_PX,
        hovermode="x unified",
        legend={"orientation": "h", "y": -0.2},
        margin={"l": 10, "r": 10, "t": 50, "b": 10},
        font_family="Arial, sans-serif",
        # no drag to zoom, so a swipe over a chart scrolls the page on phones
        dragmode=False,
    )
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    return fig


def add_threshold(
    fig: go.Figure, value: float, label: str, colour: str, dash: str
) -> None:
    fig.add_hline(
        y=value,
        line_dash=dash,
        line_color=colour,
        annotation_text=label,
        annotation_position="top left",
    )


def chart_hours(
    forecast_run: pd.Timestamp, as_of: pd.Timestamp, min_hours: int, ahead_hours: int
) -> int:
    """
    Hours shown from the forecast run: at least min_hours, and up to ahead_hours past
    as_of when that is later, so a snapshot during or after the event still shows what
    comes next. The forecast window cuts this where the data ends.
    """
    hours_to_now = int((as_of - forecast_run.floor("h")) / pd.Timedelta(hours=1)) + 1
    return max(min_hours, hours_to_now + ahead_hours)


def add_now_line(fig: go.Figure, start: pd.Timestamp, now: pd.Timestamp) -> go.Figure:
    """
    Dotted vertical line at the snapshot time, labelled "Now", with the hours from the
    chart start up to now shaded grey, because that part of the forecast has already
    happened.
    """
    if now > start:
        fig.add_vrect(
            x0=start,
            x1=now,
            fillcolor=config.MUTED_GREY,
            opacity=config.PAST_SHADE_OPACITY,
            layer="below",
            line_width=0,
        )
    fig.add_shape(
        type="line",
        x0=now,
        x1=now,
        y0=0,
        y1=1,
        yref="paper",
        line={"color": config.MUTED_GREY, "dash": "dot", "width": 1},
    )
    fig.add_annotation(
        x=now, y=1, yref="paper", text="Now", showarrow=False, yanchor="bottom"
    )
    return fig


def forecast_window(
    forecast: pd.DataFrame, forecast_run: pd.Timestamp, hours: int
) -> pd.DataFrame:
    """Rows from the forecast run's hour up to `hours` later, so every point shows the same span"""
    start = forecast_run.floor("h")
    end = start + pd.Timedelta(hours=hours)
    return forecast[(forecast["time"] >= start) & (forecast["time"] < end)]


def temperature_chart(forecast: pd.DataFrame, title_prefix: str = "") -> go.Figure:
    colours = config.CHART_COLOURS
    fig = go.Figure()
    fig.add_scatter(
        x=forecast["time"],
        y=forecast["air_temp_c"],
        name="Air",
        line_color=colours["air"],
    )
    # uncertainty band of the rail model: upper edge first, the lower edge fills up to it
    fig.add_scatter(
        x=forecast["time"],
        y=forecast["rail_temp_c"] + config.RAIL_UNCERTAINTY_C,
        line_width=0,
        showlegend=False,
        hoverinfo="skip",
    )
    fig.add_scatter(
        x=forecast["time"],
        y=forecast["rail_temp_c"] - config.RAIL_UNCERTAINTY_C,
        name=f"Rail ±{config.RAIL_UNCERTAINTY_C:.0f}°C (model range)",
        line_width=0,
        fill="tonexty",
        fillcolor=colours["rail_band"],
        hoverinfo="skip",
    )
    fig.add_scatter(
        x=forecast["time"],
        y=forecast["rail_temp_c"],
        name="Rail (estimate)",
        line_color=colours["rail"],
    )
    add_threshold(
        fig, config.HEAT_DAY_C, "Heat day 30°C (LHMT)", colours["threshold"], "dash"
    )
    add_threshold(
        fig,
        config.RAIL_SPEED_LIMIT_C,
        f"Rail {config.RAIL_SPEED_LIMIT_C:.0f}°C (team assumption)",
        colours["assumption"],
        "dot",
    )
    return base_layout(fig, f"{title_prefix}Air and rail temperature", "°C")


def gust_chart(
    forecast: pd.DataFrame, severe_gust_ms: float, title_prefix: str = ""
) -> go.Figure:
    colours = config.CHART_COLOURS
    fig = go.Figure()
    fig.add_scatter(
        x=forecast["time"],
        y=forecast["gust_ms"],
        name="Gusts",
        line_color=colours["gust"],
    )
    add_threshold(
        fig, config.GUST_HAZARDOUS_MS, "Hazardous (LHMT)", colours["threshold"], "dash"
    )
    add_threshold(fig, severe_gust_ms, "Severe (LHMT)", colours["rail"], "dash")
    return base_layout(fig, f"{title_prefix}Wind gusts", "m/s")


def rain_chart(forecast: pd.DataFrame, title_prefix: str = "") -> go.Figure:
    colours = config.CHART_COLOURS
    rain_12h = forecast["precip_mm"].rolling(RAIN_WINDOW_H, min_periods=1).sum()
    fig = go.Figure()
    fig.add_bar(
        x=forecast["time"],
        y=forecast["precip_mm"],
        name="Rain per hour",
        marker_color=colours["rain"],
    )
    fig.add_scatter(
        x=forecast["time"],
        y=rain_12h,
        name="Rain in last 12 h",
        line_color=colours["air"],
    )
    add_threshold(
        fig,
        config.RAIN_HAZARDOUS_MM_12H,
        "Hazardous, 12 h total (LHMT)",
        colours["threshold"],
        "dash",
    )
    return base_layout(fig, f"{title_prefix}Rain", "mm")
