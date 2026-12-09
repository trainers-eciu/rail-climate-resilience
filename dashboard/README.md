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
file named `DEMO_DATA` is in that folder, the app shows a DEMO DATA banner. If a file
named `SIMULATED_WEATHER` is there, it shows a SIMULATED WEATHER banner and marks every
forecast chart as SIMULATED. With both files, one banner says both.

The screen has five tabs: an overview with the map and the most urgent actions, all
actions as cards, the inspection list, the forecast charts per point (the 72 h after the
forecast run, even when `forecast.csv` covers more), and how it works.
Places are named by the stations around them (e.g. "10-13 km past Kaišiadorys towards
Radviliškis"). Internal segment IDs appear only as small "Ref" text.

## Using the map

The map is on the Overview tab. At start it shows the whole line, coloured by priority,
on a light grey background.

- **Read the line.** Each 1 km stretch has the colour of its priority: red = Act now,
  orange = Prepare, yellow = Watch, dark grey = Normal. More urgent stretches are also
  drawn thicker. The legend in the lower left corner lists every colour.
- **Hover a stretch** to see its place, priority, alerts, forest zone and how many metres
  of it trees can hit the wires.
- **Switch layers** in the box in the upper right corner:
  - background: "Light grey map" (default) or "Colourful map",
  - extra layers, drawn as dashed lines: trees that can hit the wires, trees that can
    fall on the track, and forest within 10 m of the track,
  - points: top tree hotspots, forecast points, and level crossings and substations.
    Hover a point for details.

  "What the map layers mean", under the map, explains each layer in one sentence.
- **Zoom and pan** with the + and - buttons, the mouse wheel or by dragging.
- **Jump to a problem.** Every action card (Overview and Actions tabs) and every
  inspection card has a "Show on map" button. It opens the Overview tab and zooms the map
  to that stretch, drawn in red with a black outline and a marker. "Show whole line",
  above the map, zooms back out.
- **Open the spot elsewhere.** "Open in OpenStreetMap" on each card opens the exact
  location in a new browser tab, e.g. on a phone in the field.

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
`DEMO_DATA`. Delete `SIMULATED_WEATHER` too if the weather files are a real forecast,
and keep it (or copy it in) for simulated weather. No code change is needed. The loader stops with a clear error if a file
misses a column.

## Input files

| File | From | Columns |
| --- | --- | --- |
| `segments.geojson` | tree-fall layer | `segment_id, km_start, km_end, length_m, zone1_m, zone2_m, zone3_m, worst_zone, min_forest_dist_m, nearest_station, max_tree_height_m, tree_can_reach, reach_m, tree_can_reach_wire, reach_wire_m` |
| `hotspots.csv` | tree-fall layer | `rank, segment_id, km_start, km_end, zone, length_m, lat, lon, nearest_station, max_tree_height_m, min_tree_dist_m, location, reason` |
| `assets.geojson` | tree-fall layer | `asset_type, osm_id, name, segment_id, km, dist_to_track_m, ...` |
| `sensitivity.csv` | tree-fall layer | `min_dist_m, min_height_m, layer (wire/track), reach_km, reach_pct, n_segments, top5_segment_ids` |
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
If the log has no run in the 14 days before the forecast, the inspection tab warns that
its list is not meaningful until the log is updated.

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
14 days) cannot find the damage in time: it starts more than 2 days after the last alert
day, before the last alert day, or it is already overdue.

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
