import pandas as pd
import pytest

import config
from loader import load_data


def test_demo_data_loads_with_all_contract_columns():
    data = load_data(config.DATA_DIR)
    assert data.is_demo
    assert data.is_simulated_weather
    assert data.notes == []
    assert len(data.segments) > 0
    assert set(data.alerts["segment_id"]) <= set(data.segments["segment_id"])


def test_without_markers_data_is_neither_demo_nor_simulated(tmp_path):
    for source in config.DATA_DIR.iterdir():
        if source.name not in (
            config.DEMO_MARKER_FILE,
            config.SIMULATED_WEATHER_MARKER_FILE,
        ):
            (tmp_path / source.name).write_bytes(source.read_bytes())
    data = load_data(tmp_path)
    assert not data.is_demo
    assert not data.is_simulated_weather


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
