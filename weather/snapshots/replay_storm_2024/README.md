# Snapshot: replay of the July 2024 storm

Made with `uv run python weather/run.py --replay storm_2024`. Real archived forecasts
(Open-Meteo, ICON model), not simulated. The event: 28–29 July 2024, a storm from Sunday
afternoon into Monday with strong gusts and very heavy rain. News reports at the time
(LRT, 29 July 2024) mention about 30 train services affected, hour-long delays on the
Vilnius–Klaipėda route, a power cut at Radviliškis station, and over 90 mm of rain in
12 hours around Šiauliai and Telšiai.

- `alerts.csv`, `forecast.csv`, `weather_points.csv`, 72 h charts: the forecast as it was
  on **27 July 2024 at 06:00**, 2 days before the peak (29 July).
- `lead_times.csv`, `chart_lead_times.png`: how far ahead each segment-day was warned.

## Results

Each forecast point's alerts are copied to its 1 km segments (about 20 per point), so
segment-days repeat the same forecast. **Point-days count each forecast once** and are
the safer numbers to quote. "Observed" is checked two ways: against the model's own
short-range forecast (ICON), and against the independent ERA5 reanalysis.

| Hazard | Observed by | Point-days: hits / missed / false alarms | Segment-days: hits / missed / false alarms | Hits warned ≥ 24 h ahead (point-days) |
|---|---|---|---|---|
| Wind | short-range forecast | 33 / 2 / 1 | 689 / 43 / 22 | 91 % (median 42 h) |
| Wind | ERA5 reanalysis | 34 / 2 / 0 | 711 / 43 / 0 | 91 % (median 43 h) |
| Rain | short-range forecast | 33 / 0 / 3 | 699 / 0 / 55 | 94 % (median 42 h) |
| Rain | ERA5 reanalysis | 32 / 0 / 4 | 667 / 0 / 87 | 94 % (median 42 h) |

All numbers are in `replay_summary.csv`, per segment in `lead_times.csv` (short-range
forecast) and `lead_times_era5.csv` (ERA5). The result holds against the independent
reference.

- Heaviest rain: 108.7 mm in 12 h between Šiauliai and Telšiai and 105.5 mm at
  Radviliškis on 29 July (short-range forecast), both flagged 42 h ahead. This matches the
  reported 90+ mm there.
- Strongest gust: 27.6 m/s at Radviliškis on 29 July (short-range forecast; ERA5 has 31.1
  m/s there), flagged 42 h ahead. LHMT had forecast gusts of 22–27 m/s.
- Missed: 2 point-days of wind on 28 July near the coast (between Plungė and Kretinga, and
  Kretinga), against both references: gusts were reached but no forecast morning had
  flagged them.
- Some severity was under-forecast: against the short-range forecast, 107 wind and 131
  rain segment-days were flagged as hazardous but reached severe.

## Rail model sensitivity

`rail_sensitivity.csv`: no rail alerts in any case (highest rail 27.5 to 31.5°C), as
expected for a cool, stormy day. See `weather/CALIBRATION.md`.

"Observed" means the most recent forecast for each hour (short-range model), not station
measurements. Lead times are on the safe side, see the weather README.
