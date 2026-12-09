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

## Results (segment-days, 377 segments)

| Hazard | Hits | Missed | False alarms | Hits warned ≥ 24 h ahead |
|---|---|---|---|---|
| Wind | 689 | 43 | 22 | 90 % |
| Rain | 699 | 0 | 55 | 96 % |

Median lead time of all hits: 42 h.

- Heaviest rain: 108.7 mm in 12 h between Šiauliai and Telšiai and 105.5 mm at
  Radviliškis on 29 July, both flagged 42 h ahead. This matches the reported 90+ mm there.
- Strongest gust: 27.6 m/s at Radviliškis on 29 July, flagged 42 h ahead (severe, inland
  threshold 24 m/s). LHMT had forecast gusts of 22–27 m/s.
- Missed: 43 segment-days of wind on 28 July near the coast (between Plungė and Kretinga,
  and Kretinga), where gusts were reached but no forecast morning had flagged them.
- Some severity was under-forecast: 107 wind and 131 rain segment-days were flagged as
  hazardous but reached severe.

## Rail model sensitivity

`rail_sensitivity.csv`: no rail alerts in any case (highest rail 27.5 to 31.5°C), as
expected for a cool, stormy day. See `weather/CALIBRATION.md`.

"Observed" means the most recent forecast for each hour (short-range model), not station
measurements. Lead times are on the safe side, see the weather README.
