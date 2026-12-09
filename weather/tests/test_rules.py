import config
import pandas as pd
import rules

FORECAST_RUN = pd.Timestamp("2026-07-01 00:00", tz=config.TIMEZONE)


def calm_hourly(day_count: int = 7) -> pd.DataFrame:
    """Hourly weather that triggers no rule, starting at FORECAST_RUN"""
    times = pd.date_range(FORECAST_RUN, periods=day_count * 24, freq="h")
    return pd.DataFrame(
        {
            "time": times,
            "air_temp_c": 20.0,
            "gust_ms": 5.0,
            "precip_mm": 0.0,
            "rail_temp_c": 25.0,
        }
    )


def set_hot_days(
    hourly: pd.DataFrame, day_numbers: list[int], temp_c: float = 31.0
) -> None:
    """Set the 15:00 air temperature of the given days (0 = first day)"""
    for day_number in day_numbers:
        hot_time = FORECAST_RUN + pd.Timedelta(days=day_number, hours=15)
        hourly.loc[hourly["time"] == hot_time, "air_temp_c"] = temp_c


def test_calm_weather_gives_no_alerts():
    assert rules.point_alerts(calm_hourly(), FORECAST_RUN, "inland").empty


def test_two_hot_days_are_hazardous():
    hourly = calm_hourly()
    set_hot_days(hourly, [0, 1])
    alerts = rules.point_alerts(hourly, FORECAST_RUN, "inland")
    assert alerts["rule"].tolist() == ["karstis_30", "karstis_30"]
    assert set(alerts["level"]) == {config.LEVEL_HAZARDOUS}


def test_three_hot_days_in_a_row_are_a_severe_heatwave():
    hourly = calm_hourly()
    set_hot_days(hourly, [0, 1, 2])
    alerts = rules.point_alerts(hourly, FORECAST_RUN, "inland")
    assert alerts["rule"].tolist() == ["kaitra_3day"] * 3
    assert set(alerts["level"]) == {config.LEVEL_SEVERE}


def test_heat_rows_stay_in_72_hours_but_later_days_count():
    hourly = calm_hourly()
    set_hot_days(hourly, [2, 3, 4])
    alerts = rules.point_alerts(hourly, FORECAST_RUN, "inland")
    assert alerts["rule"].tolist() == ["kaitra_3day"]
    assert alerts["lead_time_h"].tolist() == [2 * 24 + 15]


def test_heat_beyond_72_hours_gives_no_rows():
    hourly = calm_hourly()
    set_hot_days(hourly, [4, 5, 6])
    assert rules.point_alerts(hourly, FORECAST_RUN, "inland").empty


def test_hot_days_with_a_gap_are_not_a_heatwave():
    hourly = calm_hourly()
    set_hot_days(hourly, [0, 1, 3])
    alerts = rules.point_alerts(hourly, FORECAST_RUN, "inland")
    assert set(alerts["level"]) == {config.LEVEL_HAZARDOUS}


def test_severe_gust_depends_on_area():
    hourly = calm_hourly()
    hourly.loc[30, "gust_ms"] = 25.0
    inland = rules.point_alerts(hourly, FORECAST_RUN, "inland")
    coastal = rules.point_alerts(hourly, FORECAST_RUN, "coastal")
    assert inland["level"].tolist() == [config.LEVEL_SEVERE]
    assert inland["rule"].tolist() == ["labai_smarkus_vejas_24"]
    assert coastal["level"].tolist() == [config.LEVEL_HAZARDOUS]
    assert coastal["lead_time_h"].tolist() == [30.0]


def test_wind_after_72_hours_is_ignored():
    hourly = calm_hourly()
    hourly.loc[80, "gust_ms"] = 30.0
    assert rules.point_alerts(hourly, FORECAST_RUN, "inland").empty


def test_rail_rule_is_marked_unverified():
    hourly = calm_hourly()
    hourly.loc[13, "rail_temp_c"] = 51.0
    alerts = rules.point_alerts(hourly, FORECAST_RUN, "inland")
    assert alerts["hazard"].tolist() == ["rail"]
    assert alerts["verified"].tolist() == [False]


def test_rain_sums_over_12_hours():
    hourly = calm_hourly()
    hourly.loc[10:17, "precip_mm"] = 2.0
    alerts = rules.point_alerts(hourly, FORECAST_RUN, "inland")
    assert alerts["rule"].tolist() == ["smarkus_lietus_15mm_12h"]
    assert alerts["value"].tolist() == [16.0]
    assert alerts["lead_time_h"].tolist() == [17.0]


def test_alerts_spread_to_every_mapped_segment():
    hourly = calm_hourly()
    hourly.loc[30, "gust_ms"] = 16.0
    point_alerts = rules.point_alerts(hourly, FORECAST_RUN, "inland")
    point_alerts.insert(0, "point_id", "WP-01")
    segment_map = pd.DataFrame(
        {
            "segment_id": ["VK-000", "VK-001", "VK-002"],
            "point_id": ["WP-01", "WP-01", "WP-02"],
        }
    )
    table = rules.alerts_per_segment(point_alerts, segment_map, FORECAST_RUN)
    assert table["segment_id"].tolist() == ["VK-000", "VK-001"]
    assert table.columns.tolist() == [
        "segment_id",
        "point_id",
        "date",
        "hazard",
        "level",
        "value",
        "threshold",
        "rule",
        "verified",
        "forecast_run",
        "lead_time_h",
    ]


def test_heatwave_already_under_way_stays_severe():
    hourly = calm_hourly()
    set_hot_days(hourly, [0, 1, 2])
    forecast_run = FORECAST_RUN + pd.Timedelta(days=2, hours=8)
    alerts = rules.point_alerts(hourly, forecast_run, "inland")
    assert alerts["date"].tolist() == [forecast_run.date()]
    assert alerts["rule"].tolist() == ["kaitra_3day"]
