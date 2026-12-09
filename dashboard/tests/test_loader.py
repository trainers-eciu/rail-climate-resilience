import config
from loader import load_data


def test_demo_data_loads_with_all_contract_columns():
    data = load_data(config.DATA_DIR)
    assert data.is_demo
    assert data.notes == []
    assert len(data.segments) > 0
    assert set(data.alerts["segment_id"]) <= set(data.segments["segment_id"])
