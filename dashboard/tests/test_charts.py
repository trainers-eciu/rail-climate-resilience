import pandas as pd
import plotly.graph_objects as go

from charts import add_now_line, chart_hours, forecast_window

TZ = "Europe/Vilnius"


def test_forecast_window_keeps_hours_from_run_hour():
    times = pd.date_range("2026-07-20T00:00", periods=7 * 24, freq="h", tz=TZ)
    forecast = pd.DataFrame({"time": times})
    run = pd.Timestamp("2026-07-20T06:37", tz=TZ)
    window = forecast_window(forecast, run, hours=72)
    assert len(window) == 72
    assert window["time"].iloc[0] == pd.Timestamp("2026-07-20T06:00", tz=TZ)


def test_now_line_shades_the_past():
    start = pd.Timestamp("2026-06-26 06:00", tz="Europe/Vilnius")
    now = start + pd.Timedelta(hours=30)
    fig = add_now_line(go.Figure(), start, now)
    shade, line = fig.layout.shapes
    assert shade.type == "rect"
    assert pd.Timestamp(shade.x1) == now
    assert line.type == "line"


def test_no_shade_before_the_event():
    start = pd.Timestamp("2026-06-26 06:00", tz="Europe/Vilnius")
    fig = add_now_line(go.Figure(), start, start)
    assert [shape.type for shape in fig.layout.shapes] == ["line"]


def test_chart_hours_reach_past_now():
    run = pd.Timestamp("2026-06-26 06:00", tz=TZ)
    assert chart_hours(run, run, min_hours=72, ahead_hours=24) == 72
    during = run + pd.Timedelta(hours=80)
    assert chart_hours(run, during, min_hours=72, ahead_hours=24) == 105
