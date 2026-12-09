# weather: forecast and alert engine

Fetches a 7-day hourly weather forecast for points along the Vilnius–Klaipėda line,
estimates rail temperature, applies heat, rail, wind and rain alert rules and writes
alerts per 1 km segment for the dashboard.

## How to run

From the repo root (see the root README for setup):

```bash
uv run python weather/run.py          # live forecast  -> weather/output/
uv run python weather/run.py --demo   # SIMULATED heatwave -> weather/output/demo/
uv run pytest weather                 # tests
```

Demo mode replaces the forecast with a synthetic heatwave, useful when there is no heat
(e.g. in winter). It always uses the same summer forecast run, 20 July 2026 06:00
(`DEMO_FORECAST_RUN` in `config.py`), so its outputs are the same on every run. They go to
a separate folder, every chart says SIMULATED, and an empty `SIMULATED_WEATHER` file is
written next to them: the dashboard shows a SIMULATED WEATHER banner when it finds that
file in its data folder, so copied demo data stays labelled.

## Inputs

- **Weather:** [Open-Meteo forecast API](https://open-meteo.com/en/docs) (free, no key),
  hourly `temperature_2m`, `wind_speed_10m`, `wind_gusts_10m`, `precipitation`,
  `shortwave_radiation`, wind in m/s, 7 forecast days plus the past 2 days (only used to
  count a heatwave already under way), time zone Europe/Vilnius.
- **Segments:** `tree_risk/output/segments.geojson` (1 km segments `VK-000` … `VK-376`,
  WGS84). If the file is missing, segment positions are estimated from straight lines
  between the hub stations, scaled to the 376.5 km line length.

## Forecast points

18 points: the 8 hub stations (Vilnius, Kaišiadorys, Radviliškis, Šiauliai, Telšiai,
Plungė, Kretinga, Klaipėda) plus points roughly every 20 km between them along the line.
Every segment takes the alerts of the forecast point nearest to its centre.

## Rail temperature model (estimate)

```
T_rail = T_air + (1 − R) × G / h_eff
```

| Symbol | Meaning | Value |
|---|---|---|
| `G` | solar radiation (Open-Meteo `shortwave_radiation`) | W/m² |
| `R` | solar reflectance of bare weathered rail steel | 0.25 |
| `h_eff` | effective heat-loss coefficient | 40 W/(m²·K) |

In full sun (850 W/m²) bare rail comes out about 16°C above air, within the published
range of up to about 20°C. Rail reaches 50°C only at about 34°C air in full sun, so rail
alerts are rare. The result is an **estimate**, not a measurement.

## Alert rules

All thresholds are in `config.py`.

| Hazard | Rule (`rule` in alerts.csv) | Level | Source |
|---|---|---|---|
| Heat | daily max air ≥ 30°C on 1–2 days (`karstis_30`) | 2 hazardous | LHMT official criteria |
| Heat | daily max air ≥ 30°C on 3+ days in a row (`kaitra_3day`) | 3 severe | LHMT official criteria |
| Rail | estimated rail temperature ≥ 50°C (`rail_50c_team_assumption`) | 3 speed-restriction risk | **team assumption, not verified** |
| Wind | max gust ≥ 15 m/s (`smarkus_vejas_15`) | 2 hazardous | LHMT official criteria |
| Wind | max gust ≥ 24 m/s inland, ≥ 28 m/s coastal (`labai_smarkus_vejas_24` / `_28`) | 3 severe | LHMT official criteria (since Nov 2024) |
| Rain | ≥ 15 mm in 12 h (`smarkus_lietus_15mm_12h`) | 2 hazardous | LHMT official criteria |
| Rain | ≥ 50 mm in 12 h (`labai_smarkus_lietus_50mm_12h`) | 3 severe | LHMT official criteria |

- All alerts cover the next 72 h only, so every `lead_time_h` is at most 72. To count a
  3-day heatwave, heat also looks at the past 2 days and the days after 72 h: a hot day
  inside the 72 h that belongs to a 3+ day run is severe ("kaitra"), even if the rest of
  the run lies outside the window.
- Rain is summed over the past 12 h (trailing window, it never looks ahead).
- Coastal points (Kretinga district, Klaipėda district, Klaipėda city) use the 28 m/s
  severe gust threshold, all others 24 m/s.
- Per segment and day, only the highest level of each hazard is kept.

## Outputs (`weather/output/`)

| File | Content |
|---|---|
| `alerts.csv` | one row per segment, day and hazard that triggers (no row = no alert): `segment_id, point_id, date, hazard, level, value, threshold, rule, verified, forecast_run, lead_time_h` |
| `forecast.csv` | hourly values per point from the forecast run's hour onwards (up to 7 days): `point_id, time, air_temp_c, wind_ms, gust_ms, precip_mm, radiation_wm2, rail_temp_c` |
| `weather_points.csv` | `point_id, name, lat, lon, km_from_vilnius, area, segment_ids` |
| `chart_*_72h.png` | 72 h temperature, wind and rain for one example point (Radviliškis) |
| `demo/` | the same files from demo mode, plus `chart_heatwave_simulated.png` |

Only the charts and `weather_points.csv` are committed. The live `alerts.csv` and
`forecast.csv` change with every run, so they stay local (see `.gitignore`). For a fixed
data set, use a snapshot in `snapshots/`: currently
`snapshots/demo_heatwave_2026-07-20/` (SIMULATED heatwave).

`value` is in °C (heat, rail), m/s (wind) or mm per 12 h (rain). `lead_time_h` is the time
from `forecast_run` to the first hour that crosses the threshold, never negative. All
coordinates are WGS84.

## Assumptions

- **50°C rail limit:** team assumption, not verified. A published source is being looked for.
- **R = 0.25, h_eff = 40 W/(m²·K):** literature values fitted on published field data, not
  calibrated on this line yet.
- **Coastal boundary:** points west of 21.5°E are coastal. This is an approximate line
  for the Kretinga district boundary along the track. A point wrongly marked inland gets
  the lower, more cautious threshold.
- **Nearest point:** weather at a segment equals the forecast at the nearest point, up to
  about 10–15 km away.
- **Demo heatwave:** synthetic numbers chosen to trigger the heat and rail rules, not a
  real event.
