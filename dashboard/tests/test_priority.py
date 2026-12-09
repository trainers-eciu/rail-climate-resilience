import datetime as dt

import pandas as pd

from priority import (
    Priority,
    add_alert_priority,
    alert_priority,
    alert_table,
    consecutive_runs,
)


def test_wind_where_trees_reach_wires_is_act_now():
    assert alert_priority("wind", 2, True, True, 3) == Priority.ACT_NOW


def test_wind_prepare_cases():
    assert alert_priority("wind", 3, False, False, 3) == Priority.PREPARE
    assert alert_priority("wind", 2, False, False, 1) == Priority.PREPARE
    assert alert_priority("wind", 2, False, True, 3) == Priority.PREPARE


def test_hazardous_wind_away_from_trees_is_watch():
    assert alert_priority("wind", 2, False, False, 3) == Priority.WATCH


def test_other_hazards_depend_on_level_only():
    assert alert_priority("heat", 3, True, True, 1) == Priority.PREPARE
    assert alert_priority("rain", 2, True, True, 1) == Priority.WATCH


def test_consecutive_runs():
    assert consecutive_runs([1, 2, 3, 7, 9, 10]) == [(1, 3), (7, 7), (9, 10)]
    assert consecutive_runs([]) == []


def test_alert_table_groups_neighbours():
    segments = pd.DataFrame(
        {
            "segment_id": ["VK-000", "VK-001", "VK-002", "VK-003"],
            "nearest_station": ["A", "A", "B", "B"],
            "tree_can_reach_wire": [True, True, False, True],
            "tree_can_reach": [True, True, False, True],
            "worst_zone": [3, 3, 3, 3],
        }
    )
    day = dt.date(2026, 7, 21)
    alerts = pd.DataFrame(
        {
            "segment_id": ["VK-000", "VK-001", "VK-003"],
            "hazard": ["wind"] * 3,
            "level": [2] * 3,
            "date": [day] * 3,
            "lead_time_h": [30.0, 31.0, 32.0],
        }
    )
    table = alert_table(add_alert_priority(alerts, segments), segments)
    assert list(table["Segments"]) == ["VK-000–VK-001", "VK-003"]
    assert list(table["Place"]) == ["near A", "near B"]
    assert list(table["Priority"]) == ["Act now", "Act now"]
    assert table["Lead time (h)"].iloc[0] == 30
