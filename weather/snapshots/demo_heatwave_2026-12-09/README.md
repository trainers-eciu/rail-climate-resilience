# Snapshot: SIMULATED heatwave (demo mode, run on 2026-12-09)

A fixed copy of `uv run python weather/run.py --demo`, so the dashboard and slides have
alert data without running the engine. The weather is **SIMULATED**, not a forecast: a
synthetic 7-day heatwave (daily max air 28, 31, 33, 36, 32, 27, 25°C, coastal points 2°C
cooler), dated 9 to 15 December 2026 because demo mode starts on the day it runs.

- `alerts.csv`: heat level 3 ("kaitra") on all 377 segments, estimated rail temperature
  ≥ 50°C (team assumption) on 343 segments.
- `forecast.csv`, `weather_points.csv`, charts: same layout as the live outputs.

This snapshot will be replaced by a replay of a real event.
