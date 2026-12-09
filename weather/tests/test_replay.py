import datetime as dt

import config
import pandas as pd
import pytest
import replay

ISSUE = pd.Timestamp("2026-06-26 06:00", tz=config.TIMEZONE)


def archive_with_lead_days(lead_days: list[int]) -> pd.DataFrame:
    """Archive rows for 4 days from midnight of ISSUE's day, air temp = 10 * lead day"""
    times = pd.date_range(ISSUE.normalize(), periods=4 * 24, freq="h")
    tables = []
    for lead_day in lead_days:
        tables.append(
            pd.DataFrame(
                {
                    "time": times,
                    "lead_day": lead_day,
                    "air_temp_c": 10.0 * lead_day,
                    "wind_ms": 1.0,
                    "gust_ms": 2.0,
                    "precip_mm": 0.0,
                    "radiation_wm2": 0.0,
                }
            )
        )
    return pd.concat(tables, ignore_index=True)


@pytest.mark.parametrize(
    ("hours_ahead", "lead_day"),
    [(-5, 0), (0, 0), (1, 1), (24, 1), (24.5, 2), (48, 2), (72, 3)],
)
def test_lead_day_only_uses_forecasts_issued_by_the_morning(hours_ahead, lead_day):
    assert replay.lead_day_needed(hours_ahead) == lead_day


def test_issued_forecast_picks_the_right_lead_day_per_hour():
    forecast = replay.issued_forecast(archive_with_lead_days([0, 1, 2, 3]), ISSUE)
    by_time = forecast.set_index("time")["air_temp_c"]
    assert by_time[ISSUE - pd.Timedelta(hours=1)] == 0.0
    assert by_time[ISSUE + pd.Timedelta(hours=5)] == 10.0
    assert by_time[ISSUE + pd.Timedelta(hours=30)] == 20.0
    assert by_time[ISSUE + pd.Timedelta(hours=60)] == 30.0
    assert forecast["time"].is_unique


def test_issued_forecast_leaves_out_hours_the_archive_lacks():
    forecast = replay.issued_forecast(archive_with_lead_days([0, 1]), ISSUE)
    assert forecast["time"].max() == ISSUE + pd.Timedelta(hours=24)


def test_issue_times_run_every_morning_up_to_the_last_day():
    mornings = replay.issue_times("2026-06-27", "2026-07-01")
    assert len(mornings) == config.REPLAY_DAYS_BEFORE + 5
    assert mornings[0] == pd.Timestamp("2026-06-22 06:00", tz=config.TIMEZONE)
    assert mornings[-1] == pd.Timestamp("2026-07-01 06:00", tz=config.TIMEZONE)


def test_peak_day_has_most_alerts_and_takes_the_earliest_on_a_tie():
    days = [dt.date(2026, 6, 27), dt.date(2026, 6, 28), dt.date(2026, 6, 29)]
    observed = pd.DataFrame({"date": [days[1], days[1], days[2], days[2]]})
    assert replay.peak_day(observed, days) == days[1]


def alert_rows(rows: list[tuple]) -> pd.DataFrame:
    return pd.DataFrame(
        rows,
        columns=[
            "segment_id",
            "point_id",
            "hazard",
            "date",
            "level",
            "value",
            "forecast_run",
            "lead_time_h",
        ],
    )


def test_lead_time_table_finds_hits_false_alarms_and_misses():
    day = dt.date(2026, 6, 28)
    forecasts = alert_rows(
        [
            (
                "VK-001",
                "WP-01",
                "heat",
                day,
                2,
                31.0,
                "2026-06-26T06:00:00+03:00",
                57.0,
            ),
            (
                "VK-001",
                "WP-01",
                "heat",
                day,
                3,
                33.0,
                "2026-06-27T06:00:00+03:00",
                33.0,
            ),
            (
                "VK-002",
                "WP-01",
                "heat",
                day,
                2,
                30.5,
                "2026-06-27T06:00:00+03:00",
                33.0,
            ),
            (
                "VK-001",
                "WP-01",
                "wind",
                day,
                2,
                16.0,
                "2026-06-27T06:00:00+03:00",
                40.0,
            ),
        ]
    )
    observed = alert_rows(
        [
            ("VK-001", "WP-01", "heat", day, 3, 32.0, "", 0.0),
            ("VK-003", "WP-02", "heat", day, 2, 30.2, "", 0.0),
        ]
    )
    table = replay.lead_time_table(forecasts, observed, [day], ["heat"])
    outcomes = dict(zip(table["segment_id"], table["outcome"], strict=True))
    assert outcomes == {"VK-001": "hit", "VK-002": "false_alarm", "VK-003": "missed"}
    hit = table[table["segment_id"] == "VK-001"].iloc[0]
    assert hit["first_warning_run"] == "2026-06-26T06:00:00+03:00"
    assert hit["lead_time_h"] == 57.0
    assert hit["forecast_level"] == 3
    assert "wind" not in set(table["hazard"])


def test_outcome_summary_counts_each_forecast_point_once_per_day():
    day = dt.date(2024, 7, 29)
    lead_times = pd.DataFrame(
        {
            "segment_id": ["VK-000", "VK-001", "VK-002", "VK-003"],
            "point_id": ["WP-01", "WP-01", "WP-01", "WP-02"],
            "hazard": ["wind", "wind", "wind", "wind"],
            "date": [day, day, day, day],
            "outcome": ["hit", "hit", "hit", "missed"],
            "lead_time_h": [42.0, 42.0, 42.0, None],
        }
    )
    summary = replay.outcome_summary(lead_times, "test").set_index("counted_as")
    assert summary.loc["segment-days", "hits"] == 3
    assert summary.loc["point-days", "hits"] == 1
    assert summary.loc["point-days", "missed"] == 1
    assert summary.loc["point-days", "hits_warned_24h_share"] == 1.0
