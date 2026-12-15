# Snapshot: replay of the June-July 2026 heatwave

Made with `uv run python weather/run.py --replay heatwave_2026`. Real archived forecasts
(Open-Meteo, ICON model), not simulated. The event: 27 June to 1 July 2026, an official
LHMT "kaitra" (3+ days with a daily max of 30°C or more).

- `alerts.csv`, `forecast.csv`, `weather_points.csv`, 72 h charts: the forecast as it was
  on **26 June 2026 at 06:00**, 2 days before the peak (28 June).
- `lead_times.csv`, `chart_lead_times.png`: how far ahead each segment-day was warned.

## Results

Each forecast point's alerts are copied to its 1 km segments (about 20 per point), so
segment-days repeat the same forecast. **Point-days count each forecast once** and are
the safer numbers to quote. "Observed" is checked two ways: against the model's own
short-range forecast (ICON), and against the independent ERA5 reanalysis.

| Hazard | Observed by | Point-days: hits / missed / false alarms | Segment-days: hits / missed / false alarms | Hits warned ≥ 24 h ahead (point-days) |
|---|---|---|---|---|
| Heat | short-range forecast | 47 / 0 / 4 | 990 / 0 / 77 | 100 % (median 54 h) |
| Heat | ERA5 reanalysis | 33 / 0 / 18 | 686 / 0 / 381 | 100 % (median 53 h) |
| Rail ≥ 50°C (team assumption) | either | 0 / 0 / 1 | 0 / 0 / 21 | n/a |

All numbers are in `replay_summary.csv`, per segment in `lead_times.csv` (short-range
forecast) and `lead_times_era5.csv` (ERA5).

- No hot day was missed against either reference. Every hit was flagged 2 to 3 days ahead
  (30 to 58 h). The engine only looks 72 h ahead, so that is close to the longest
  possible warning.
- ERA5 is cooler at the peaks (e.g. 31.8°C at Radviliškis), so against ERA5 more flagged
  days stayed just under 30°C and count as false alarms (18 of 51 flagged point-days).
  The event itself was officially confirmed as a "kaitra" by LHMT from station data.
- 30 June does not appear: neither the forecasts nor the event reached 30°C that day.
- Rail: the 26 June forecast put one stretch between Kaišiadorys and Radviliškis at 53°C
  on 28 June (37.9°C air). Neither reference reached 50°C there, so this is a false
  alarm (1 point-day, 21 segment-days). Rail temperature is an estimate.

## Rail model sensitivity

`rail_sensitivity.csv` reruns the rail estimate with the cooler and hotter end of its
±3°C range and the white-coating scenario. Central: highest rail 47.8°C, no alerts.
Hotter end: 51.1°C, 262 rail alert segment-days. Coating scenario: 38.9°C. See
`weather/CALIBRATION.md`.

"Observed" means the most recent forecast for each hour (short-range model), not station
measurements. Lead times are on the safe side, see the weather README.
