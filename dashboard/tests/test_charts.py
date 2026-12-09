import pandas as pd

from charts import forecast_window

TZ = "Europe/Vilnius"


def test_forecast_window_keeps_hours_from_run_hour():
    times = pd.date_range("2026-07-20T00:00", periods=7 * 24, freq="h", tz=TZ)
    forecast = pd.DataFrame({"time": times})
    run = pd.Timestamp("2026-07-20T06:37", tz=TZ)
    window = forecast_window(forecast, run, hours=72)
    assert len(window) == 72
    assert window["time"].iloc[0] == pd.Timestamp("2026-07-20T06:00", tz=TZ)
