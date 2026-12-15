"""
Simulated sensors: readings, sensor alerts and confirmation of forecast alerts.

There is no hardware. Readings are made from the scenario's own hourly forecast at the
sensor's forecast point, so sensors and forecast tell one story. A sensor only knows
readings up to "now" (the snapshot time), never the future.

Three sensor types:
- wind (weather station): confirms or does not confirm forecast wind alerts on its
  segment, it raises no alert of its own
- rail (rail temperature): confirms or does not confirm forecast rail alerts on its
  segment. A rail alert that is not confirmed no longer sets the priority. On a day the
  forecast had no rail alert, a reading at the rail limit raises a sensor alert
- water (culvert water level): raises its own alerts, hazard "water"
"""

import datetime as dt

import numpy as np
import pandas as pd

import config

SENSOR_COLUMNS = [
    "sensor_id",
    "sensor_type",
    "segment_id",
    "location",
    "unit",
    "illustrative",
    "simulated",
]
READING_COLUMNS = ["sensor_id", "time", "value", "unit", "simulated"]
FORECAST_SOURCE = "forecast"
SENSOR_SOURCE = "sensor"


def wind_readings(
    gust_ms: np.ndarray, factor: float, noise_ms: float, rng: np.random.Generator
) -> np.ndarray:
    """Gusts at the station: forecast gusts times the station factor, plus noise"""
    readings = gust_ms * factor + rng.normal(0, noise_ms, len(gust_ms))
    return np.clip(readings, 0, None)


def rail_readings(
    rail_c: np.ndarray, scale: float, noise_c: float, rng: np.random.Generator
) -> np.ndarray:
    """Rail temperature: forecast rail temperature times the scale, plus noise"""
    return rail_c * scale + rng.normal(0, noise_c, len(rail_c))


def water_levels(
    precip_mm: np.ndarray,
    gain_pct_per_mm: float,
    drain_share_per_h: float,
    max_pct: float,
) -> np.ndarray:
    """
    Culvert water level per hour from hourly rain, as a simple bucket.

    Each hour a fixed share of the water drains away, then the rain of that hour adds
    gain_pct_per_mm per mm. The level never goes above max_pct.
    """
    levels = []
    level_pct = 0.0
    for rain_mm in precip_mm:
        level_pct = level_pct * (1 - drain_share_per_h) + rain_mm * gain_pct_per_mm
        level_pct = min(level_pct, max_pct)
        levels.append(level_pct)
    return np.array(levels)


def with_history(hourly: pd.DataFrame, history_hours: int) -> pd.DataFrame:
    """
    Hourly forecast rows with history_hours added before the first row.

    The added hours copy the first forecast hours one period earlier, so they follow the
    same daily pattern. Readings made from them give a sensor a past before the forecast
    run, as a real sensor would have.
    """
    hourly = hourly.sort_values("time")
    history = hourly.head(history_hours).copy()
    history["time"] = history["time"] - pd.Timedelta(hours=history_hours)
    return pd.concat([history, hourly], ignore_index=True)


def observed_rail_scale(forecast_rail_c: pd.Series, observed_peak_c: float) -> float:
    """Factor that brings the forecast rail peak over the whole line to the observed peak"""
    return observed_peak_c / float(forecast_rail_c.max())


def readings_until(readings: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Readings up to and including as_of, a sensor cannot see the future"""
    return readings[readings["time"] <= as_of]


def segment_number(segment_id: str) -> int:
    return int(segment_id.split("-")[1])


def point_of_segment(weather_points: pd.DataFrame, segment_id: str) -> pd.Series:
    """The forecast point whose segment range (e.g. "VK-000..VK-010") holds the segment"""
    number = segment_number(segment_id)
    for point in weather_points.to_dict("records"):
        first_id, last_id = str(point["segment_ids"]).split("..")
        if segment_number(first_id) <= number <= segment_number(last_id):
            return pd.Series(point)
    raise ValueError(f"No forecast point covers {segment_id}")


def daily_max(readings: pd.DataFrame) -> pd.DataFrame:
    """Highest reading per sensor and day"""
    readings = readings.copy()
    readings["date"] = readings["time"].dt.date
    return (
        readings.groupby(["sensor_id", "date"])
        .agg(value=("value", "max"))
        .reset_index()
    )


def first_time_over(
    readings: pd.DataFrame, sensor_id: str, date, threshold: float
) -> pd.Timestamp:
    """Time of the first reading of a sensor on a day at or over the threshold"""
    day = readings[
        (readings["sensor_id"] == sensor_id) & (readings["time"].dt.date == date)
    ]
    return day[day["value"] >= threshold]["time"].min()


def water_level_and_rule(level_pct: float) -> tuple[int, float, str] | None:
    """Alert level, threshold and rule name for a water level, None below the alert level"""
    if level_pct >= config.WATER_SEVERE_PCT:
        return (
            config.SEVERE_LEVEL,
            config.WATER_SEVERE_PCT,
            "water_80pct_team_assumption",
        )
    if level_pct >= config.WATER_HAZARDOUS_PCT:
        return (
            config.HAZARDOUS_LEVEL,
            config.WATER_HAZARDOUS_PCT,
            "water_60pct_team_assumption",
        )
    return None


def sensor_alerts(
    sensors: pd.DataFrame,
    readings: pd.DataFrame,
    weather_points: pd.DataFrame,
    forecast_alerts: pd.DataFrame,
    as_of: pd.Timestamp,
) -> pd.DataFrame:
    """
    Alerts raised by sensors from their readings up to as_of, shaped like alerts.csv.

    One alert per sensor, day and hazard, at the highest level that day, with the daily
    maximum as value. The alert starts at the first reading over the threshold, so
    `forecast_run` holds that time and `lead_time_h` is 0. Water sensors raise alerts
    from the water level thresholds (team assumption). Rail sensors raise an alert only
    on days where the forecast had no rail alert on their segment, otherwise they confirm
    the forecast alert instead. Both rules are team assumptions, so `verified` is False.
    """
    known = readings_until(readings, as_of)
    forecast_rail_days = set(
        zip(
            forecast_alerts.loc[forecast_alerts["hazard"] == "rail", "segment_id"],
            forecast_alerts.loc[forecast_alerts["hazard"] == "rail", "date"],
        )
    )
    sensor_rows = sensors.set_index("sensor_id")
    rows = []
    for day in daily_max(known).to_dict("records"):
        sensor = sensor_rows.loc[day["sensor_id"]]
        segment_id = str(sensor["segment_id"])
        if sensor["sensor_type"] == "water":
            level_rule = water_level_and_rule(day["value"])
            hazard = "water"
        elif sensor["sensor_type"] == "rail":
            level_rule = None
            already_forecast = (segment_id, day["date"]) in forecast_rail_days
            if day["value"] >= config.RAIL_SPEED_LIMIT_C and not already_forecast:
                level_rule = (
                    config.SEVERE_LEVEL,
                    config.RAIL_SPEED_LIMIT_C,
                    "rail_50c_team_assumption",
                )
            hazard = "rail"
        else:
            continue
        if level_rule is None:
            continue
        level, threshold, rule = level_rule
        rows.append(
            {
                "segment_id": segment_id,
                "point_id": point_of_segment(weather_points, segment_id)["point_id"],
                "date": day["date"],
                "hazard": hazard,
                "level": level,
                "value": round(float(day["value"]), 1),
                "threshold": threshold,
                "rule": rule,
                "verified": False,
                "forecast_run": first_time_over(
                    known, day["sensor_id"], day["date"], threshold
                ),
                "lead_time_h": 0.0,
            }
        )
    columns = list(
        forecast_alerts.columns.drop(["source", "confirmation"], errors="ignore")
    )
    return pd.DataFrame(rows, columns=columns)


def day_is_measured(date: dt.date, as_of: pd.Timestamp) -> bool:
    """True when as_of has reached the last hourly reading of that day (23:00 local time)"""
    next_midnight = pd.Timestamp(date + dt.timedelta(days=1), tz=config.TIMEZONE)
    last_reading = next_midnight - pd.Timedelta(hours=config.SENSOR_READING_INTERVAL_H)
    return as_of >= last_reading


def confirmation_labels(
    forecast_alerts: pd.DataFrame,
    sensors: pd.DataFrame,
    readings: pd.DataFrame,
    as_of: pd.Timestamp,
) -> list[str]:
    """
    Sensor check of each forecast alert, an empty text where no sensor applies.

    Only wind and rail alerts on a segment with a sensor of that type get a label:
    "confirmed by sensor" as soon as the sensor reached the confirm threshold that day,
    "not confirmed by sensor" only when the whole day is measured (as_of at or after the
    day's last hourly reading) and the sensor stayed below, and "not yet measured"
    otherwise. A partly measured day stays "not yet measured", because the peak may
    still come later that day.
    """
    known = daily_max(readings_until(readings, as_of))
    day_max = {
        (row["sensor_id"], row["date"]): row["value"]
        for row in known.to_dict("records")
    }
    sensor_of = {
        (row["segment_id"], row["sensor_type"]): row["sensor_id"]
        for row in sensors.to_dict("records")
    }
    labels = []
    for alert in forecast_alerts.to_dict("records"):
        sensor_id = sensor_of.get((alert["segment_id"], alert["hazard"]))
        if sensor_id is None or alert["hazard"] not in config.SENSOR_CONFIRM_THRESHOLDS:
            labels.append("")
            continue
        measured = day_max.get((sensor_id, alert["date"]))
        threshold = config.SENSOR_CONFIRM_THRESHOLDS[alert["hazard"]]
        if measured is not None and measured >= threshold:
            labels.append(config.CONFIRMED)
        elif measured is not None and day_is_measured(alert["date"], as_of):
            labels.append(config.NOT_CONFIRMED)
        else:
            labels.append(config.NOT_YET_MEASURED)
    return labels


def alerts_at(
    forecast_alerts: pd.DataFrame,
    sensors: pd.DataFrame | None,
    readings: pd.DataFrame | None,
    weather_points: pd.DataFrame,
    as_of: pd.Timestamp,
) -> pd.DataFrame:
    """
    Forecast and sensor alerts as known at as_of, with `source` and `confirmation`.

    `source` is "forecast" or "sensor". Without sensors, the forecast alerts come back
    with source "forecast" and no confirmation.
    """
    alerts = forecast_alerts.copy()
    alerts["source"] = FORECAST_SOURCE
    alerts["confirmation"] = ""
    if sensors is None or readings is None:
        return alerts
    alerts["confirmation"] = confirmation_labels(alerts, sensors, readings, as_of)
    raised = sensor_alerts(sensors, readings, weather_points, forecast_alerts, as_of)
    if raised.empty:
        return alerts
    raised["source"] = SENSOR_SOURCE
    raised["confirmation"] = ""
    return pd.concat([alerts, raised], ignore_index=True)


def latest_readings(readings: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Last reading per sensor up to as_of, indexed by sensor_id"""
    known = readings_until(readings, as_of).sort_values("time")
    return known.groupby("sensor_id").last()


def sensor_threshold(sensor_type: str) -> float:
    """Alert threshold shown with a sensor: the confirm threshold or the water alert level"""
    if sensor_type == "water":
        return config.WATER_HAZARDOUS_PCT
    return config.SENSOR_CONFIRM_THRESHOLDS[sensor_type]
