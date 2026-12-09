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
)


def test_demo_data_is_a_replay_with_a_made_up_run_log():
    data = load_data(config.DATA_DIR)
    assert data.replay_text == config.DEMO_REPLAY_TEXT
    assert data.is_demo_run_log
    assert not data.is_demo
    assert not data.is_simulated_weather
    assert data.notes == []
    assert len(data.segments) > 0
    assert set(data.alerts["segment_id"]) <= set(data.segments["segment_id"])


def test_demo_story_has_act_now_and_inspection_flags():
    data = load_data(config.DATA_DIR)
    prioritised = add_alert_priority(data.alerts, data.segments)
    priorities = segment_priority(data.segments["segment_id"], prioritised)
    assert (priorities == "Act now").any()
    status = inspection_status(
        data.segments,
        data.diagnostic_runs,
        data.alerts,
        data.alerts["forecast_run"].max(),
        config.DIAGNOSTIC_INTERVAL_DAYS,
        config.INSPECTION_MARGIN_DAYS,
    )
    assert status["inspect"].any()


def test_without_markers_data_has_no_labels(tmp_path):
    for source in config.DATA_DIR.iterdir():
        if source.name not in MARKER_FILES:
            (tmp_path / source.name).write_bytes(source.read_bytes())
    data = load_data(tmp_path)
    assert not data.is_demo
    assert not data.is_simulated_weather
    assert not data.is_demo_run_log
    assert data.replay_text is None


def copy_data(target):
    for source in config.DATA_DIR.iterdir():
        (target / source.name).write_bytes(source.read_bytes())


def test_alert_on_unknown_segment_is_rejected(tmp_path):
    copy_data(tmp_path)
    alerts = pd.read_csv(tmp_path / "alerts.csv")
    alerts.loc[0, "segment_id"] = "VK-999"
    alerts.to_csv(tmp_path / "alerts.csv", index=False)
    with pytest.raises(ValueError, match="VK-999"):
        load_data(tmp_path)
