# Snapshot: SIMULATED heatwave (demo mode)

A fixed copy of `uv run python weather/run.py --demo`, so the dashboard and slides have
alert data without running the engine. The weather is **SIMULATED**, not a forecast: a
synthetic heatwave from a fixed forecast run on 20 July 2026 06:00 (daily max air 28, 31,
36, 33, 32, 27, 25°C from 20 July, coastal points 2°C cooler).

- `alerts.csv`: heat level 3 ("kaitra") on all 377 segments on 21 and 22 July, estimated
  rail temperature ≥ 50°C (team assumption) on 343 segments on 22 July. All alerts lie
  within 72 h of the run (lead times 31 to 55 h).
- `forecast.csv`, `weather_points.csv`, charts: same layout as the live outputs.
- `SIMULATED_WEATHER`: empty marker file. Copy it along with the CSVs, so the dashboard
  labels the weather as SIMULATED.

It is the example output of demo mode. For real events, see the `replay_*` snapshots.
