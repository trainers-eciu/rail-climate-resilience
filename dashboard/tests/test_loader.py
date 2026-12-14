import pandas as pd
import pytest

import config
from inspection import inspection_status
from loader import load_data
from priority import add_alert_priority, segment_priority

MARKER_FILES = (
    config.DEMO_MARKER_FILE,
    config.SIMULATED_WEATHER_MARKER_FILE,
    config.REPLAY_MARKER_FILE,
    config.DEMO_RUN_LOG_MARKER_FILE,
    config.SIMULATED_SENSORS_MARKER_FILE,
)
SENSOR_FILES = ("sensors.geojson", "sensor_readings.csv")
STORM_DIR = config.DATA_DIR / "storm_2024"
LOCAL_STORM_DIR = config.DATA_DIR / "local_storm"


def priorities(data) -> pd.Series:
    prioritised = add_alert_priority(data.alerts, data.segments)
    return segment_priority(data.segments["segment_id"], prioritised)


def inspect_flags(data) -> pd.Series:
    status = inspection_status(
        data.segments,
        data.diagnostic_runs,
        data.alerts,
        data.alerts["forecast_run"].max(),
        config.DIAGNOSTIC_INTERVAL_DAYS,
        config.INSPECTION_MARGIN_DAYS,
    )
    return status["inspect"]


@pytest.mark.parametrize("folder", list(config.SCENARIOS.values()))
def test_every_scenario_loads_with_a_made_up_run_log(folder):
    data = load_data(config.DATA_DIR / folder)
    assert data.is_demo_run_log
    assert not data.is_demo
    assert data.notes == []
    assert set(data.alerts["segment_id"]) <= set(data.segments["segment_id"])
    assert inspect_flags(data).any()


@pytest.mark.parametrize("folder", list(config.DEMO_REPLAYS))
def test_replays_are_labelled_with_their_event(folder):
    data = load_data(config.DATA_DIR / folder)
    assert data.replay_text == config.DEMO_REPLAYS[folder][1]
    assert not data.is_simulated_weather


def test_local_storm_is_simulated_and_hits_only_part_of_the_line():
    data = load_data(LOCAL_STORM_DIR)
    assert data.is_simulated_weather
    assert data.replay_text is None
    labels = priorities(data)
    assert (labels == "Act now").any()
    assert (labels == "Normal").any()


def test_real_storm_has_act_now():
    assert (priorities(load_data(STORM_DIR)) == "Act now").any()


def test_without_markers_data_has_no_labels(tmp_path):
    for source in STORM_DIR.iterdir():
        if source.name not in MARKER_FILES:
            (tmp_path / source.name).write_bytes(source.read_bytes())
    data = load_data(tmp_path)
    assert not data.is_demo
    assert not data.is_simulated_weather
    assert not data.is_demo_run_log
    assert data.replay_text is None
    assert not data.is_simulated_sensors


@pytest.mark.parametrize("folder", list(config.SCENARIOS.values()))
def test_every_scenario_has_simulated_sensors(folder):
    data = load_data(config.DATA_DIR / folder)
    assert data.is_simulated_sensors
    assert data.sensors is not None
    assert data.sensors["simulated"].all()
    assert set(data.sensors["sensor_type"]) == {"wind", "rail", "water"}


def test_without_sensor_files_the_data_loads_as_before(tmp_path):
    for source in STORM_DIR.iterdir():
        if source.name not in SENSOR_FILES:
            (tmp_path / source.name).write_bytes(source.read_bytes())
    data = load_data(tmp_path)
    assert data.sensors is None
    assert data.sensor_readings is None
    assert priorities(data).equals(priorities(load_data(STORM_DIR)))


def test_only_one_sensor_file_is_rejected(tmp_path):
    for source in STORM_DIR.iterdir():
        if source.name != "sensor_readings.csv":
            (tmp_path / source.name).write_bytes(source.read_bytes())
    with pytest.raises(ValueError, match="both"):
        load_data(tmp_path)


def test_alert_on_unknown_segment_is_rejected(tmp_path):
    for source in STORM_DIR.iterdir():
        (tmp_path / source.name).write_bytes(source.read_bytes())
    alerts = pd.read_csv(tmp_path / "alerts.csv")
    alerts.loc[0, "segment_id"] = "VK-999"
    alerts.to_csv(tmp_path / "alerts.csv", index=False)
    with pytest.raises(ValueError, match="VK-999"):
        load_data(tmp_path)
