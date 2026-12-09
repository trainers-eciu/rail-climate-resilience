"""Charts for one example forecast point, one chart per file"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import config
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

SIMULATED_PREFIX = "SIMULATED: "


def line_chart(
    hourly: pd.DataFrame,
    series: dict[str, str],
    thresholds: list[tuple[float, str]],
    title: str,
    y_label: str,
    path: Path,
) -> None:
    """
    Save a time-series chart of `series` (column -> legend label) with dashed threshold lines.

    `thresholds` holds (value, label) pairs. Colours come from seaborn's colorblind palette.
    """
    sns.set_theme(style="whitegrid", palette="colorblind")
    palette = sns.color_palette("colorblind")
    figure, axes = plt.subplots(figsize=(13, 5))
    for index, (column, label) in enumerate(series.items()):
        axes.plot(
            hourly["time"],
            hourly[column],
            label=label,
            color=palette[index],
            linewidth=2,
        )
    for index, (value, label) in enumerate(thresholds):
        line_colour = palette[len(series) + index]
        axes.axhline(
            value, color=line_colour, linestyle="--", linewidth=1.5, label=label
        )
    axes.set_title(title)
    axes.set_ylabel(y_label)
    axes.set_xlabel(f"Local time ({config.TIMEZONE})")
    axes.xaxis.set_major_formatter(
        mdates.DateFormatter("%d %b %H:%M", tz=hourly["time"].dt.tz)
    )
    axes.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=9)
    figure.autofmt_xdate()
    figure.tight_layout()
    figure.savefig(path, dpi=config.CHART_DPI)
    plt.close(figure)


def place_label(point: pd.Series) -> str:
    """Station name and coordinates, for chart titles read by people outside the team"""
    return f"{point['name']} ({point['lat']:.2f}°N, {point['lon']:.2f}°E)"


def save_example_charts(
    hourly: pd.DataFrame,
    point: pd.Series,
    window: pd.DataFrame,
    output_dir: Path,
    simulated: bool,
    title_prefix: str = "",
) -> list[Path]:
    """
    Save the temperature, wind and rain charts of one point for the 72 h alert window.

    In demo mode, titles start with SIMULATED and an extra chart shows the whole
    synthetic heatwave. Otherwise titles start with `title_prefix` (e.g. for a replay).
    """
    prefix = SIMULATED_PREFIX if simulated else title_prefix
    source = "SIMULATED" if simulated else "forecast"
    place = place_label(point)
    severe_gust_ms = config.GUST_SEVERE_MS[point["area"]]
    paths = []

    path = output_dir / "chart_temperature_72h.png"
    line_chart(
        window,
        {
            "air_temp_c": f"Air temperature ({source})",
            "rail_temp_c": "Rail temperature (estimate)",
        },
        [
            (
                config.RAIL_RESTRICTION_C,
                "50°C rail limit (team assumption, not verified)",
            ),
            (config.HEAT_DAY_MIN_C, "30°C hot day (LHMT official criteria)"),
        ],
        f"{prefix}72 h air and estimated rail temperature, {place}",
        "Temperature (°C)",
        path,
    )
    paths.append(path)

    path = output_dir / "chart_wind_72h.png"
    line_chart(
        window,
        {"wind_ms": f"Mean wind ({source})", "gust_ms": f"Max gust ({source})"},
        [
            (config.GUST_HAZARDOUS_MS, "15 m/s hazardous (LHMT official criteria)"),
            (
                severe_gust_ms,
                f"{severe_gust_ms:.0f} m/s severe, {point['area']} (LHMT official criteria)",
            ),
        ],
        f"{prefix}72 h wind gusts, {place}",
        "Wind speed (m/s)",
        path,
    )
    paths.append(path)

    path = output_dir / "chart_rain_72h.png"
    line_chart(
        window,
        {"rain_window_mm": f"Rain over the past {config.RAIN_WINDOW_H} h ({source})"},
        [
            (
                config.RAIN_HAZARDOUS_MM,
                "15 mm in 12 h hazardous (LHMT official criteria)",
            ),
            (config.RAIN_SEVERE_MM, "50 mm in 12 h severe (LHMT official criteria)"),
        ],
        f"{prefix}72 h rain, {place}",
        "Rain (mm per 12 h)",
        path,
    )
    paths.append(path)

    if simulated:
        path = output_dir / "chart_heatwave_simulated.png"
        line_chart(
            hourly,
            {
                "air_temp_c": "Air temperature (SIMULATED)",
                "rail_temp_c": "Rail temperature (estimate)",
            },
            [
                (
                    config.RAIL_RESTRICTION_C,
                    "50°C rail limit (team assumption, not verified)",
                ),
                (config.HEAT_DAY_MIN_C, "30°C hot day (LHMT official criteria)"),
            ],
            f"{prefix}heatwave demo, air and estimated rail temperature, {place}",
            "Temperature (°C)",
            path,
        )
        paths.append(path)
    return paths


LEAD_TIME_BINS = [
    (0.0, 12.0, "0-12 h"),
    (12.0, 24.0, "12-24 h"),
    (24.0, 48.0, "24-48 h"),
    (48.0, 72.1, "48-72 h"),
]
MISSED_LABEL = "missed"


def lead_time_label(outcome: str, lead_time_h: float) -> str:
    """Bar label of one lead-time row: its lead-time bin, or "missed\""""
    if outcome == "missed":
        return MISSED_LABEL
    for low_h, high_h, label in LEAD_TIME_BINS:
        if low_h <= lead_time_h < high_h:
            return label
    return LEAD_TIME_BINS[-1][2]


def lead_time_chart(lead_times: pd.DataFrame, event_title: str, path: Path) -> None:
    """
    Bar chart of how far ahead the event was warned, in segment-days per hazard.

    Hits are binned by lead time, missed segment-days get their own bar. False alarms
    are left out here, they are counted in lead_times.csv.
    """
    sns.set_theme(style="whitegrid", palette="colorblind")
    shown = lead_times[lead_times["outcome"] != "false_alarm"].copy()
    shown["warned"] = [
        lead_time_label(outcome, lead_time_h)
        for outcome, lead_time_h in zip(shown["outcome"], shown["lead_time_h"])
    ]
    order = [label for _, _, label in LEAD_TIME_BINS] + [MISSED_LABEL]
    figure, axes = plt.subplots(figsize=(10, 5))
    sns.countplot(data=shown, x="warned", hue="hazard", order=order, ax=axes)
    axes.set_title(f"REPLAY, {event_title}: how far ahead the engine warned (estimate)")
    axes.set_xlabel("Warning before the first hour over the threshold")
    axes.set_ylabel("Segment-days")
    figure.tight_layout()
    figure.savefig(path, dpi=config.CHART_DPI)
    plt.close(figure)
