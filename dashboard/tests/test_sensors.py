import datetime as dt

import numpy as np
import pandas as pd
import pytest

import config
from inspection import inspection_status
from loader import load_data
from map_view import sensor_popup, sparkline_svg
from places import stations_from_table
from priority import Priority, add_alert_priority, alert_table
from sensors import (
    alerts_at,
    observed_rail_scale,
    readings_until,
    water_levels,
    wind_readings,
    with_history,
)

TZ = config.TIMEZONE
DAY_ONE = dt.date(2026, 7, 21)
DAY_TWO = dt.date(2026, 7, 22)
RUN = pd.Timestamp("2026-07-20T06:00", tz=TZ)
WEATHER_POINTS = pd.DataFrame(
    {"point_id": ["WP-01"], "area": ["inland"], "segment_ids": ["VK-000..VK-010"]}
)


def sensor_table(rows: list[tuple[str, str, str]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "sensor_id": sensor_id,
                "sensor_type": sensor_type,
                "segment_id": segment_id,
                "location": "near a station",
                "unit": config.SENSOR_UNITS[sensor_type],
                "illustrative": False,
                "simulated": True,
            }
            for sensor_id, sensor_type, segment_id in rows
        ]
    )


def readings_table(sensor_id: str, start: str, values: list[float]) -> pd.DataFrame:
    times = pd.date_range(pd.Timestamp(start, tz=TZ), periods=len(values), freq="h")
    return pd.DataFrame(
        {
            "sensor_id": sensor_id,
            "time": times,
            "value": values,
            "unit": "",
            "simulated": True,
        }
    )


def forecast_alert(segment_id: str, date: dt.date, hazard: str, level: int) -> dict:
    return {
        "segment_id": segment_id,
        "point_id": "WP-01",
        "date": date,
        "hazard": hazard,
        "level": level,
        "value": 30.0,
        "threshold": 15.0,
        "rule": "rule",
        "verified": True,
        "forecast_run": RUN,
        "lead_time_h": 30.0,
    }


def test_water_bucket_rises_drains_and_caps():
    levels = water_levels(np.array([10.0, 0.0, 0.0]), 5.0, 0.5, 100.0)
    assert list(levels) == [50.0, 25.0, 12.5]
    assert water_levels(np.array([100.0]), 5.0, 0.1, 100.0)[0] == 100.0


def test_wind_readings_scale_the_forecast_and_stay_positive():
    rng = np.random.default_rng(1)
    readings = wind_readings(np.array([20.0, 0.0]), 0.5, 0.0, rng)
    assert list(readings) == [10.0, 0.0]


def test_observed_scale_brings_the_peak_to_the_observed_value():
    scale = observed_rail_scale(pd.Series([40.0, 53.0]), 47.8)
    assert 53.0 * scale == pytest.approx(47.8)


def test_no_reading_after_now():
    readings = readings_table("WL-1", "2026-07-21T00:00", [1.0, 2.0, 3.0])
    known = readings_until(readings, pd.Timestamp("2026-07-21T01:00", tz=TZ))
    assert list(known["value"]) == [1.0, 2.0]


@pytest.mark.parametrize(
    ("peak_pct", "level", "priority"),
    [
        (65.0, config.HAZARDOUS_LEVEL, Priority.WATCH),
        (85.0, config.SEVERE_LEVEL, Priority.PREPARE),
    ],
)
def test_water_sensor_raises_its_own_alert(peak_pct, level, priority):
    sensors = sensor_table([("WL-1", "water", "VK-003")])
    readings = readings_table("WL-1", "2026-07-21T00:00", [10.0, peak_pct, 40.0])
    as_of = pd.Timestamp("2026-07-21T12:00", tz=TZ)
    forecast = pd.DataFrame([forecast_alert("VK-009", DAY_ONE, "rain", 2)])
    alerts = alerts_at(forecast, sensors, readings, WEATHER_POINTS, as_of)
    water = alerts[alerts["hazard"] == "water"].iloc[0]
    assert water["source"] == "sensor"
    assert water["level"] == level
    assert water["value"] == peak_pct
    assert water["lead_time_h"] == 0
    assert not water["verified"]
    assert water["forecast_run"] == pd.Timestamp("2026-07-21T01:00", tz=TZ)
    segments = pd.DataFrame(
        {
            "segment_id": ["VK-003", "VK-009"],
            "tree_can_reach_wire": [False, False],
            "tree_can_reach": [False, False],
            "worst_zone": [3, 3],
        }
    )
    prioritised = add_alert_priority(alerts, segments)
    assert prioritised[prioritised["hazard"] == "water"]["priority"].iloc[0] == priority


def test_water_below_the_alert_level_raises_nothing():
    sensors = sensor_table([("WL-1", "water", "VK-003")])
    readings = readings_table("WL-1", "2026-07-21T00:00", [10.0, 59.9])
    forecast = pd.DataFrame([forecast_alert("VK-009", DAY_ONE, "rain", 2)])
    alerts = alerts_at(
        forecast, sensors, readings, WEATHER_POINTS, RUN + pd.Timedelta(days=3)
    )
    assert (alerts["source"] == "forecast").all()


def test_sensor_cannot_see_the_future():
    sensors = sensor_table([("WL-1", "water", "VK-003")])
    readings = readings_table("WL-1", "2026-07-21T00:00", [10.0, 90.0])
    forecast = pd.DataFrame([forecast_alert("VK-009", DAY_ONE, "rain", 2)])
    before_peak = pd.Timestamp("2026-07-21T00:00", tz=TZ)
    alerts = alerts_at(forecast, sensors, readings, WEATHER_POINTS, before_peak)
    assert (alerts["hazard"] != "water").all()


def wind_check(values: list[float], as_of: str) -> str:
    sensors = sensor_table([("WS-1", "wind", "VK-005")])
    readings = readings_table("WS-1", "2026-07-21T00:00", values)
    forecast = pd.DataFrame([forecast_alert("VK-005", DAY_ONE, "wind", 2)])
    alerts = alerts_at(
        forecast, sensors, readings, WEATHER_POINTS, pd.Timestamp(as_of, tz=TZ)
    )
    assert len(alerts) == 1
    return alerts["confirmation"].iloc[0]


def test_wind_confirmation_has_three_states():
    assert wind_check([10.0, 16.0], "2026-07-21T12:00") == config.CONFIRMED
    assert wind_check([10.0, 14.0], "2026-07-21T23:00") == config.NOT_CONFIRMED
    assert wind_check([10.0, 16.0], "2026-07-20T12:00") == config.NOT_YET_MEASURED


def test_partly_measured_day_below_the_threshold_is_not_yet_measured():
    assert wind_check([10.0, 14.0], "2026-07-21T12:00") == config.NOT_YET_MEASURED
    assert wind_check([10.0, 14.0], "2026-07-21T22:59") == config.NOT_YET_MEASURED
    assert wind_check([10.0, 14.0], "2026-07-22T03:00") == config.NOT_CONFIRMED


def test_unconfirmed_wind_keeps_its_priority():
    sensors = sensor_table([("WS-1", "wind", "VK-005")])
    readings = readings_table("WS-1", "2026-07-21T00:00", [10.0])
    forecast = pd.DataFrame([forecast_alert("VK-005", DAY_ONE, "wind", 2)])
    alerts = alerts_at(
        forecast, sensors, readings, WEATHER_POINTS, RUN + pd.Timedelta(days=3)
    )
    segments = pd.DataFrame(
        {
            "segment_id": ["VK-005"],
            "tree_can_reach_wire": [True],
            "tree_can_reach": [True],
            "worst_zone": [3],
        }
    )
    prioritised = add_alert_priority(alerts, segments)
    assert prioritised["confirmation"].iloc[0] == config.NOT_CONFIRMED
    assert prioritised["priority"].iloc[0] == Priority.ACT_NOW


def rail_case(
    values_day_one: list[float], as_of: str = "2026-07-21T23:00"
) -> pd.DataFrame:
    """Rail alerts on day one and two at the sensor segment and day one next to it"""
    sensors = sensor_table([("RT-1", "rail", "VK-005")])
    readings = readings_table("RT-1", "2026-07-21T10:00", values_day_one)
    forecast = pd.DataFrame(
        [
            forecast_alert("VK-005", DAY_ONE, "rail", 3),
            forecast_alert("VK-005", DAY_TWO, "rail", 3),
            forecast_alert("VK-006", DAY_ONE, "rail", 3),
            forecast_alert("VK-005", DAY_ONE, "heat", 3),
        ]
    )
    alerts = alerts_at(
        forecast, sensors, readings, WEATHER_POINTS, pd.Timestamp(as_of, tz=TZ)
    )
    segments = pd.DataFrame(
        {
            "segment_id": ["VK-005", "VK-006"],
            "tree_can_reach_wire": [False, False],
            "tree_can_reach": [False, False],
            "worst_zone": [3, 3],
        }
    )
    return add_alert_priority(alerts, segments)


def test_unconfirmed_rail_alert_drops_out_of_the_priority_on_its_own_segment_only():
    alerts = rail_case([45.0, 47.5])
    by_key = {
        (row["segment_id"], row["date"], row["hazard"]): row
        for row in alerts.to_dict("records")
    }
    own_day_one = by_key[("VK-005", DAY_ONE, "rail")]
    assert own_day_one["confirmation"] == config.NOT_CONFIRMED
    assert own_day_one["priority"] == Priority.NORMAL
    own_day_two = by_key[("VK-005", DAY_TWO, "rail")]
    assert own_day_two["confirmation"] == config.NOT_YET_MEASURED
    assert own_day_two["priority"] == Priority.PREPARE
    neighbour = by_key[("VK-006", DAY_ONE, "rail")]
    assert neighbour["confirmation"] == ""
    assert neighbour["priority"] == Priority.PREPARE
    heat = by_key[("VK-005", DAY_ONE, "heat")]
    assert heat["priority"] == Priority.PREPARE


def test_partly_measured_rail_day_keeps_the_forecast_priority():
    alerts = rail_case([45.0, 47.5], as_of="2026-07-21T18:00")
    own = alerts[
        (alerts["segment_id"] == "VK-005")
        & (alerts["hazard"] == "rail")
        & (alerts["date"] == DAY_ONE)
    ].iloc[0]
    assert own["confirmation"] == config.NOT_YET_MEASURED
    assert own["priority"] == Priority.PREPARE


def test_confirmed_rail_alert_keeps_its_priority_and_raises_no_duplicate():
    alerts = rail_case([48.0, 51.0])
    own = alerts[(alerts["segment_id"] == "VK-005") & (alerts["hazard"] == "rail")]
    assert len(own) == 2
    day_one = own[own["date"] == DAY_ONE].iloc[0]
    assert day_one["confirmation"] == config.CONFIRMED
    assert day_one["priority"] == Priority.PREPARE


def test_rail_sensor_raises_an_alert_the_forecast_did_not_have():
    sensors = sensor_table([("RT-1", "rail", "VK-005")])
    readings = readings_table("RT-1", "2026-07-21T10:00", [48.0, 50.5])
    forecast = pd.DataFrame([forecast_alert("VK-009", DAY_ONE, "wind", 2)])
    as_of = pd.Timestamp("2026-07-21T18:00", tz=TZ)
    alerts = alerts_at(forecast, sensors, readings, WEATHER_POINTS, as_of)
    raised = alerts[alerts["source"] == "sensor"]
    assert list(raised["hazard"]) == ["rail"]
    assert raised["value"].iloc[0] == 50.5


def test_without_sensors_the_alerts_only_get_a_source():
    forecast = pd.DataFrame([forecast_alert("VK-005", DAY_ONE, "wind", 2)])
    alerts = alerts_at(forecast, None, None, WEATHER_POINTS, RUN)
    assert list(alerts["source"]) == ["forecast"]
    assert list(alerts["confirmation"]) == [""]


def test_sparkline_has_a_point_per_reading():
    svg = sparkline_svg([1.0, 2.0, 3.0], 2.5, "#0072B2")
    assert svg.startswith("<svg")
    assert 'stroke="#0072B2"' in svg
    assert svg.count(",") == 3


def snapshot_alerts(folder: str, snapshot: str) -> tuple[pd.DataFrame, pd.Timestamp]:
    data = load_data(config.DATA_DIR / folder)
    as_of = pd.Timestamp(config.SNAPSHOTS[folder][snapshot]).tz_convert(TZ)
    alerts = alerts_at(
        data.alerts, data.sensors, data.sensor_readings, data.weather_points, as_of
    )
    return add_alert_priority(alerts, data.segments), as_of


def test_storm_2024_during_shows_a_confirmed_and_an_unconfirmed_station():
    alerts, _ = snapshot_alerts("storm_2024", "During")
    wind = alerts[alerts["hazard"] == "wind"]
    assert (wind["confirmation"] == config.CONFIRMED).any()
    assert (wind["confirmation"] == config.NOT_CONFIRMED).any()


def test_every_scenario_starts_with_unmeasured_sensor_checks():
    for folder in config.SNAPSHOTS:
        alerts, _ = snapshot_alerts(folder, "Before")
        checked = alerts[alerts["confirmation"] != ""]
        assert (checked["confirmation"] == config.NOT_YET_MEASURED).all()
        assert (alerts["source"] == "forecast").all()


def test_heatwave_rail_sensor_catches_the_false_alarm():
    alerts, _ = snapshot_alerts("heatwave_2026", "During")
    rail = alerts[alerts["hazard"] == "rail"]
    at_sensor = rail[rail["segment_id"] == "VK-089"].iloc[0]
    assert at_sensor["confirmation"] == config.NOT_CONFIRMED
    assert at_sensor["priority"] == Priority.NORMAL
    others = rail[rail["segment_id"] != "VK-089"]
    assert (others["priority"] == Priority.PREPARE).all()
    data = load_data(config.DATA_DIR / "heatwave_2026")
    sensors = data.sensors
    readings = data.sensor_readings
    assert sensors is not None and readings is not None
    rail_ids = sensors.loc[sensors["sensor_type"] == "rail", "sensor_id"]
    rail_readings = readings[readings["sensor_id"].isin(rail_ids)]
    assert rail_readings["value"].max() < config.RAIL_SPEED_LIMIT_C


@pytest.mark.parametrize("folder", list(config.SNAPSHOTS))
def test_after_the_event_stretches_need_inspection(folder):
    data = load_data(config.DATA_DIR / folder)
    alerts, as_of = snapshot_alerts(folder, "After")
    status = inspection_status(
        data.segments,
        data.diagnostic_runs,
        alerts,
        as_of,
        config.DIAGNOSTIC_INTERVAL_DAYS,
        config.INSPECTION_MARGIN_DAYS,
    )
    assert status["inspect"].any()


def test_alert_table_splits_the_stretch_at_the_sensor():
    data = load_data(config.DATA_DIR / "heatwave_2026")
    alerts, _ = snapshot_alerts("heatwave_2026", "During")
    segments = data.segments.reset_index(drop=True)
    table = alert_table(alerts, segments, [])
    rail = table[table["Hazard"] == "Rail temperature"]
    assert set(rail["Sensor check"]) == {"", config.NOT_CONFIRMED}
    assert set(rail["Priority"]) == {"Prepare", "Normal"}


INTERNAL_TEXTS = ["FMEA", "F-0", "roadmap", "VK-", "Zone", "Illustrative"]


def test_history_copies_the_first_hours_one_period_earlier():
    times = pd.date_range("2026-07-20T06:00", periods=48, freq="h", tz=TZ)
    hourly = pd.DataFrame({"time": times, "gust_ms": range(48)})
    extended = with_history(hourly, 24)
    assert len(extended) == 72
    assert extended["time"].iloc[0] == times[0] - pd.Timedelta(hours=24)
    assert list(extended["gust_ms"].head(24)) == list(range(24))


@pytest.mark.parametrize("folder", list(config.SNAPSHOTS))
def test_sensor_popups_are_for_dispatchers_and_have_a_past_at_before(folder):
    data = load_data(config.DATA_DIR / folder)
    assert data.sensors is not None and data.sensor_readings is not None
    before = pd.Timestamp(config.SNAPSHOTS[folder]["Before"]).tz_convert(TZ)
    for sensor in data.sensors.to_dict("records"):
        popup = sensor_popup(sensor, data.sensor_readings, before)
        assert "<svg" in popup
        for text in INTERNAL_TEXTS:
            assert text not in popup


@pytest.mark.parametrize("folder", list(config.SNAPSHOTS))
def test_alert_rows_shown_to_dispatchers_name_places_not_ids(folder):
    data = load_data(config.DATA_DIR / folder)
    alerts, _ = snapshot_alerts(folder, "During")
    segments = data.segments.sort_values("km_start").reset_index(drop=True)
    table = alert_table(alerts, segments, stations_from_table(data.stations))
    shown = table.drop(columns=["Ref"]).astype(str)
    for column in shown.columns:
        for text in INTERNAL_TEXTS:
            assert not shown[column].str.contains(text).any(), (column, text)
