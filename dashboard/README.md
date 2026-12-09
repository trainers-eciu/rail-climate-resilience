# Dashboard

A decision-support prototype for one question: **where on the line is the risk right now,
and what should we do about it?** It combines the tree-fall layer (`tree_risk/`) with the
weather alerts (`weather/`) on 1 km segments.

## Run

```bash
uv run streamlit run dashboard/app.py
```

Run it from the repo root, so Streamlit picks up `.streamlit/config.toml` (brand theme,
usage statistics switched off). The app reads every file from `dashboard/data/`. If a
file named `DEMO_DATA` is in that folder, the app shows a DEMO DATA banner.

The screen has five tabs: an overview with the map and the most urgent actions, all
actions as cards, the inspection list, the forecast charts per point, and how it works.
Places are named by the stations around them (e.g. "10-13 km past Kaišiadorys towards
Radviliškis"). Internal segment IDs appear only as small "Ref" text.
Every action and inspection card has a "Show on map" button, which zooms the overview map
to that stretch, and a link that opens the spot in OpenStreetMap. The map uses a light
grey basemap (Esri World Gray Canvas, no API key needed), with OpenStreetMap as an
alternative in the layer box.

## Demo data

`dashboard/data/` holds made-up demo files with the exact shared formats. To regenerate
them (same seed, same files):

```bash
uv run python dashboard/make_dummy_data.py
```

Line geometry, forest zones, tree reach to the track, assets and station positions are
copied from `tree_risk/output/` as stand-in data. Everything else is made up: tree reach
to the wires, hotspots, the sensitivity table, the weather (a storm near Kaišiadorys, a
heatwave in the middle of the line, rain near Klaipėda) and the diagnostic run log.

To use real files, copy them into `dashboard/data/` with the same names and delete
`DEMO_DATA`. No code change is needed. The loader stops with a clear error if a file
misses a column.

## Input files

| File | From | Columns |
| --- | --- | --- |
| `segments.geojson` | tree-fall layer | `segment_id, km_start, km_end, length_m, zone1_m, zone2_m, zone3_m, worst_zone, min_forest_dist_m, nearest_station, max_tree_height_m, tree_can_reach, reach_m, tree_can_reach_wire, reach_wire_m` |
| `hotspots.csv` | tree-fall layer | `rank, segment_id, km_start, km_end, zone, length_m, lat, lon, nearest_station, max_tree_height_m, min_tree_dist_m, location, reason` |
| `assets.geojson` | tree-fall layer | `asset_type, osm_id, name, segment_id, km, dist_to_track_m, ...` |
| `sensitivity.csv` | tree-fall layer | `min_dist_m, min_height_m, layer, reach_km, reach_pct, n_segments, top5_segment_ids` |
| `alerts.csv` | weather engine | `segment_id, point_id, date, hazard, level, value, threshold, rule, verified, forecast_run, lead_time_h` |
| `forecast.csv` | weather engine | `point_id, time, air_temp_c, wind_ms, gust_ms, precip_mm, radiation_wm2, rail_temp_c` |
| `weather_points.csv` | weather engine | `point_id, name, lat, lon, km_from_vilnius, area, segment_ids` |
| `hubs.geojson` (optional) | tree-fall layer | `station, km`: station positions, only used for place names |
| `diagnostic_runs.csv` | track operator | `run_id, status (done/planned), start_time, end_time, km_start, km_end` |

If `tree_can_reach_wire` and `reach_wire_m` are missing, reach to the track is used
instead and the app says so.

`diagnostic_runs.csv` is a log of diagnostic train runs. A run covers a segment when its
km range contains the segment midpoint, so a run stopped partway covers only part of the
line. Times are local (Europe/Vilnius).

## Priority rule

| Priority | Rule |
| --- | --- |
| Act now | Wind alert (any level) where trees can reach the wires |
| Prepare | Severe wind anywhere, or hazardous wind near forest (Zone 1 or 2) or where trees can reach the track, or any severe heat, rail or rain alert |
| Watch | Any other alert |
| Normal | No alert |

A segment takes the most urgent priority of its alerts.

## Inspection rule

A segment is listed for inspection when a weather alert hits it on or after the day of
its last diagnostic run, and the next run (the next planned run, or the last run plus
14 days) starts more than 2 days after the last alert day.

## Assumptions

- Weather thresholds are official criteria of the national weather service (LHMT).
- The 50°C rail rule is a team assumption.
- The diagnostic train interval of about two weeks is a stated assumption.
- Tree results are a screening and need field checks. Zone 3 means outside the 10 m
  forest buffer, not safe.

All tunable values, including the brand colours, are in `config.py`. The Streamlit theme
in `.streamlit/config.toml` repeats the brand colours, because Streamlit reads its theme
only from that file.

## Tests

```bash
uv run pytest
```
