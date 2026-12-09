# Snapshot: replay of the June-July 2026 heatwave

Made with `uv run python weather/run.py --replay heatwave_2026`. Real archived forecasts
(Open-Meteo, ICON model), not simulated. The event: 27 June – 1 July 2026, an official
LHMT "kaitra" (3+ days with a daily max of 30°C or more).

- `alerts.csv`, `forecast.csv`, `weather_points.csv`, 72 h charts: the forecast as it was
  on **26 June 2026 at 06:00**, 2 days before the peak (28 June).
- `lead_times.csv`, `chart_lead_times.png`: how far ahead each segment-day was warned.

## Results (segment-days, 377 segments)

| Hazard | Hits | Missed | False alarms | Hits warned ≥ 24 h ahead |
|---|---|---|---|---|
| Heat | 990 | 0 | 77 | 100 % (median 54 h) |
| Rail ≥ 50°C (team assumption) | 0 | 0 | 21 | n/a |

- Every hot segment-day was flagged 2 to 3 days ahead (30 to 58 h). The engine only looks
  72 h ahead, so that is close to the longest possible warning.
- 30 June does not appear: neither the forecasts nor the event reached 30°C that day.
- 68 hit segment-days were forecast as severe ("kaitra") but reached hazardous only: the
  forecast was on the cautious side.
- Rail: the 26 June forecast put one stretch between Kaišiadorys and Radviliškis at 53°C
  on 28 June (37.9°C air). The most recent forecast stayed under 50°C there, so these 21
  segment-days count as false alarms. Rail temperature is an estimate.

## Rail model sensitivity

`rail_sensitivity.csv` reruns the rail estimate with the cooler and hotter end of its
±3°C range and the white-coating scenario. Central: highest rail 47.8°C, no alerts.
Hotter end: 51.1°C, 262 rail alert segment-days. Coating scenario: 38.9°C. See
`weather/CALIBRATION.md`.

"Observed" means the most recent forecast for each hour (short-range model), not station
measurements. Lead times are on the safe side, see the weather README.
