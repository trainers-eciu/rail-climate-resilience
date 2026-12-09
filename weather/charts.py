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
) -> list[Path]:
    """
    Save the temperature, wind and rain charts of one point for the 72 h alert window.

    In demo mode, titles start with SIMULATED and an extra chart shows the whole
    synthetic heatwave.
    """
    prefix = SIMULATED_PREFIX if simulated else ""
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
