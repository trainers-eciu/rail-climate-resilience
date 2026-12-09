"""SIMULATED heatwave weather for demo mode (pure logic, no I/O)"""

import config
import numpy as np
import pandas as pd

# hour of the day when the synthetic air temperature is lowest, the peak is 12 h later
COLDEST_HOUR = 3


def simulated_hourly_weather(first_day: pd.Timestamp, area: str) -> pd.DataFrame:
    """
    Synthetic hourly weather for one point: a SIMULATED heatwave, not a forecast.

    Starts at midnight of `first_day` (timezone-aware) and lasts one day per value in
    DEMO_DAILY_MAX_AIR_C. Air temperature follows a daily cosine between the night minimum
    and that day's maximum, radiation a clear-sky sine between sunrise and sunset. Wind is
    a light, steady breeze and there is no rain. Coastal points are slightly cooler.
    """
    day_count = len(config.DEMO_DAILY_MAX_AIR_C)
    times = pd.date_range(first_day.normalize(), periods=day_count * 24, freq="h")
    hour_of_day = times.hour.to_numpy()
    day_index = np.repeat(np.arange(day_count), 24)

    daily_max_c = np.array(config.DEMO_DAILY_MAX_AIR_C)[day_index]
    if area == "coastal":
        daily_max_c = daily_max_c - config.DEMO_COASTAL_COOLING_C
    daily_shape = 0.5 * (1 - np.cos(2 * np.pi * (hour_of_day - COLDEST_HOUR) / 24))
    air_temp_c = config.DEMO_NIGHT_MIN_AIR_C + daily_shape * (
        daily_max_c - config.DEMO_NIGHT_MIN_AIR_C
    )

    daylight_hours = config.DEMO_SUNSET_H - config.DEMO_SUNRISE_H
    sun_shape = np.sin(np.pi * (hour_of_day - config.DEMO_SUNRISE_H) / daylight_hours)
    radiation_wm2 = config.DEMO_PEAK_RADIATION_WM2 * np.clip(sun_shape, 0.0, None)
    radiation_wm2[
        (hour_of_day < config.DEMO_SUNRISE_H) | (hour_of_day > config.DEMO_SUNSET_H)
    ] = 0.0

    return pd.DataFrame(
        {
            "time": times,
            "air_temp_c": air_temp_c.round(1),
            "wind_ms": config.DEMO_WIND_MS,
            "gust_ms": config.DEMO_GUST_MS,
            "precip_mm": 0.0,
            "radiation_wm2": radiation_wm2.round(0),
        }
    )
