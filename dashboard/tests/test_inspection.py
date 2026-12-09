import datetime as dt

import pandas as pd

from inspection import inspection_status, run_log_is_out_of_date

TZ = "Europe/Vilnius"
AS_OF = pd.Timestamp("2026-07-20T06:00", tz=TZ)
SEGMENTS = pd.DataFrame(
    {"segment_id": ["VK-000", "VK-001"], "km_start": [0.0, 1.0], "km_end": [1.0, 2.0]}
)


def make_runs(planned_start: str | None) -> pd.DataFrame:
    rows = [("done", "2026-07-14T08:00", "2026-07-14T16:00", 0.0, 2.0)]
    if planned_start is not None:
        rows.append(("planned", planned_start, planned_start, 0.0, 2.0))
    runs = pd.DataFrame(
        rows, columns=["status", "start_time", "end_time", "km_start", "km_end"]
    )
    runs["start_time"] = pd.to_datetime(runs["start_time"]).dt.tz_localize(TZ)
    runs["end_time"] = pd.to_datetime(runs["end_time"]).dt.tz_localize(TZ)
    return runs


def make_alerts(day: dt.date) -> pd.DataFrame:
    return pd.DataFrame({"segment_id": ["VK-000"], "date": [day]})


def status(runs: pd.DataFrame, alerts: pd.DataFrame) -> pd.DataFrame:
    return inspection_status(
        SEGMENTS, runs, alerts, AS_OF, interval_days=14, margin_days=2
    )


def test_hit_after_run_with_late_next_run_is_flagged():
    result = status(make_runs("2026-07-28T08:00"), make_alerts(dt.date(2026, 7, 21)))
    assert list(result["inspect"]) == [True, False]
    assert result["days_since_last_run"].iloc[0] == 5


def test_next_run_soon_after_event_is_not_flagged():
    result = status(make_runs("2026-07-22T08:00"), make_alerts(dt.date(2026, 7, 21)))
    assert not result["inspect"].iloc[0]


def test_alert_before_last_run_is_not_flagged():
    result = status(make_runs("2026-07-28T08:00"), make_alerts(dt.date(2026, 7, 10)))
    assert not result["inspect"].iloc[0]


def test_without_planned_run_next_run_is_last_run_plus_interval():
    result = status(make_runs(None), make_alerts(dt.date(2026, 7, 21)))
    assert result["next_run"].iloc[0] == pd.Timestamp("2026-07-28T16:00", tz=TZ)
    assert result["inspect"].iloc[0]


def test_run_log_close_to_forecast_is_up_to_date():
    assert not run_log_is_out_of_date(make_runs(None), AS_OF, interval_days=14)


def test_run_log_ending_long_before_forecast_is_out_of_date():
    december = pd.Timestamp("2026-12-09T20:00", tz=TZ)
    assert run_log_is_out_of_date(make_runs("2026-07-28T08:00"), december, 14)


def test_empty_run_log_is_out_of_date():
    empty = make_runs(None).iloc[0:0]
    assert run_log_is_out_of_date(empty, AS_OF, interval_days=14)


def test_overdue_estimated_next_run_is_flagged():
    runs = make_runs(None)
    runs["start_time"] = runs["start_time"] - pd.Timedelta(days=24)
    runs["end_time"] = runs["end_time"] - pd.Timedelta(days=24)
    result = status(runs, make_alerts(dt.date(2026, 7, 22)))
    assert result["next_run"].iloc[0] < AS_OF
    assert result["inspect"].iloc[0]


def test_planned_run_before_event_end_is_flagged():
    result = status(make_runs("2026-07-21T08:00"), make_alerts(dt.date(2026, 7, 22)))
    assert result["inspect"].iloc[0]
