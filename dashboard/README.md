# Dashboard

A decision-support prototype for one question: **where on the line is the risk right now,
and what should we do about it?** It combines the tree-fall layer (`tree_risk/`) with the
weather alerts (`weather/`) on 1 km segments.

## Run

```bash
uv run streamlit run dashboard/app.py
```

Run it from the repo root, so Streamlit picks up `.streamlit/config.toml` (brand theme,
usage statistics switched off). A switch under the title picks a scenario, a second one
the moment (before, during or after the event, see [Moments](#moments-before-during-and-after)). Each scenario
is one folder in `dashboard/data/` with a full set of input files (see
[Demo data](#demo-data)), listed in `SCENARIOS` in `config.py`. The files are read once
per server and kept in memory, because they don't change while the app runs. Restart
the app after changing them.

### Run with Docker

```bash
docker compose up -d --build
```

Then open http://localhost:8501. For another host port, copy `.env.example` to `.env`
next to `compose.yaml` and change `DASHBOARD_PORT` there (git ignores `.env`), or set
it in the shell: `DASHBOARD_PORT=8080 docker compose up -d`. The image
holds only the dashboard and its `data/` folder, so rebuild it after changing the data.
Streamlit needs WebSockets: a reverse proxy in front of it must pass them through.

Marker files in a scenario folder label its data with a banner:

| Marker file | Meaning | Banner |
| --- | --- | --- |
| `DEMO_DATA` | all files are made up | DEMO DATA |
| `SIMULATED_WEATHER` | the weather files are simulated | SIMULATED WEATHER, and every forecast chart is marked SIMULATED |
| `REPLAY` | the weather files are a replay of a past forecast, the file's text names the event | REPLAY with that text |
| `DEMO_RUN_LOG` | only the diagnostic run log is made up | DEMO DATA at the top of the Inspection tab, the only tab that uses the run log |
| `SIMULATED_SENSORS` | the sensor files are simulated | SIMULATED SENSOR DATA |

With no marker file, the data is shown as real.

The screen has five tabs: an overview with the map and the most urgent actions (Act now,
or Prepare when nothing is Act now), the actions as cards (the first 12, all of them in a
table below), the inspection list, the forecast charts per point (the 72 h after the
forecast run, even when `forecast.csv` covers more, with a ±3°C band for the rail
estimate), and how it works. Only the open tab is built. The layout works on phones:
there the metrics form a 2x2 grid and the legend shows only the priority colours. Cards
for stretches over 20 km show no single coordinate or OpenStreetMap link.
Places are named by the stations around them (e.g. "10-13 km past Kaišiadorys towards
Radviliškis"). Internal segment IDs appear only as small "Ref" text.

### Automatic deploy

Every push to `main` runs `.github/workflows/deploy.yaml`: it runs the tests, builds the
image (`ghcr.io/trainers-eciu/rail-climate-resilience`, tagged `latest` and with the
commit id) and deploys it to the server. If a test fails, nothing is deployed. Watch the
runs in the Actions tab, or start one there with "Run workflow".

## Using the map

The map is on the Overview tab. At start it shows the whole line, coloured by priority,
on a greyscale background.

- **Read the line.** Each 1 km stretch has the colour of its priority: red = Act now,
  orange = Prepare, yellow = Watch. Normal stretches draw nothing extra, so the thin dark
  grey track line shows there. More urgent stretches are also drawn thicker. The legend in
  the lower left corner lists every colour. The track line stays under all layers, so the
  line is visible even with every layer off.
- **Hover a stretch** to see its place, priority, alerts, forest zone and how many metres
  of it trees can hit the wires.
- **Switch layers** in the box in the upper right corner (on small maps, such as phones,
  it folds into a layer button):
  - background: "Greyscale" (default) or "Colour",
  - extra layers, drawn as dashed lines: trees that can hit the wires, trees that can
    fall on the track, and forest within 10 m of the track,
  - points: top tree hotspots, forecast points, and level crossings and substations.
    Hover a point for details,
  - "Sensors (simulated)", shown at start: one icon per sensor (💨 weather station,
    🌡️ rail temperature, 💧 culvert water level). Click one for its latest reading, the
    alert level and a chart of the last 24 hours.

  "What the map layers mean", under the map, explains each layer in one sentence.
- **Zoom and pan** with the + and - buttons, the mouse wheel or by dragging.
- **Jump to a problem.** Every action card (Overview and Actions tabs) and every
  inspection card has a "Show on map" button. It opens the Overview tab and zooms the map
  to that stretch, drawn in red with a black outline and a marker. "Show whole line",
  above the map, zooms back out.
- **Open the spot elsewhere.** "Open in OpenStreetMap" on each card opens the exact
  location in a new browser tab, e.g. on a phone in the field.

## Demo data

`dashboard/data/` holds three scenario folders. To write them again (for example after a
new tree-fall run):

```bash
uv run python dashboard/make_demo_data.py
```

| Folder | Weather | Markers |
| --- | --- | --- |
| `local_storm` (default) | simulated storm near Kaišiadorys and rain near the coast, so only part of the line is hit | `SIMULATED_WEATHER`, `DEMO_RUN_LOG`, `SIMULATED_SENSORS` |
| `storm_2024` | real replay of the 28-29 July 2024 storm (`weather/snapshots/replay_storm_2024/`), it hits the whole line | `REPLAY`, `DEMO_RUN_LOG`, `SIMULATED_SENSORS` |
| `heatwave_2026` | real replay of the 27 June to 1 July 2026 heatwave (`weather/snapshots/replay_heatwave_2026/`) | `REPLAY`, `DEMO_RUN_LOG`, `SIMULATED_SENSORS` |

Every folder has the real tree files from `tree_risk/output/`, copied unchanged. The
diagnostic run log is made up in every folder: a run every two weeks, with the event
between two runs. Every folder also has simulated sensors (see below). The script
rewrites each folder from scratch.

To use other files, put them into a scenario folder with the same names and set the
marker files to match. No code change is needed. The loader stops with a clear error if a
file misses a column.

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
| `sensors.geojson` (optional) | sensors | points (WGS84): `sensor_id, sensor_type (wind/rail/water), segment_id, location, unit, fmea_row, phase (pilot/2030-2040), illustrative, simulated` |
| `sensor_readings.csv` (optional) | sensors | `sensor_id, time, value, unit, simulated`: hourly readings |

The two sensor files are dashboard-only inputs, not part of the shared files between the
parts. They come as a pair: without them the app runs without a sensor layer.

If `tree_can_reach_wire` and `reach_wire_m` are missing, reach to the track is used
instead and the app says so.

`diagnostic_runs.csv` is a log of diagnostic train runs. A run covers a segment when its
km range contains the segment midpoint, so a run stopped partway covers only part of the
line. Times are local (Europe/Vilnius).
If the log has no run in the 14 days before the forecast, the inspection tab warns that
its list is not meaningful until the log is updated.

## Moments: before, during and after

Each scenario has three fixed moments in `config.SNAPSHOTS`: before the event (the
forecast run), at its peak and after it. The forecast and its alerts stay the same in all
three, only "now" moves. "Now" sets which sensor readings are known, the inspection list
and the "now" line in the forecast charts. The header shows both times: "Forecast from
..., situation at ...".

| Scenario | Before | During | After |
| --- | --- | --- | --- |
| Local storm | 20 Jul 2026, 06:00 | 21 Jul, 16:00 | 22 Jul, 18:00 |
| Storm 2024 | 27 Jul 2024, 06:00 | 29 Jul, 16:00 | 30 Jul, 18:00 |
| Heatwave 2026 | 26 Jun 2026, 06:00 | 29 Jun, 14:00 | 1 Jul, 18:00 |

## Simulated sensors

All sensor readings are **simulated sensor data**: no hardware, no streaming. They are
made from the scenario's own hourly forecast at the sensor's forecast point, with small
noise from a fixed seed. In the two real replays the rail sensors follow what really
happened: the forecast rail curve is scaled so its peak over the line matches the highest
rail estimate from the observed weather (`central` row of the replay's
`rail_sensitivity.csv`). In the simulated storm they follow the forecast. A sensor only
knows readings up to "now".

| Sensor | Measures | Where | FMEA row | What it does |
| --- | --- | --- | --- | --- |
| Weather station | gusts, m/s | the two top tree hotspots (near Livintai and near Kukuliškiai) | F-01 | checks forecast wind alerts on its stretch, the priority stays the same |
| Rail temperature | rail, °C | three open stretches (no forest nearby, no tree reach), one on the heatwave rail alert near Kaišiadorys | F-04 | checks forecast rail alerts on its stretch. A rail alert it did not confirm is shown as Normal. A reading of 50°C or more on a day without a forecast rail alert raises a sensor alert |
| Culvert water level | % of culvert height | three illustrative locations in the rain areas | F-07 | raises its own alerts (hazard `water`) |

A sensor check is "confirmed by sensor" when the sensor reached the alert strength that
day (hazardous gusts of 15 m/s for wind, 50°C for rail), "not confirmed by sensor" when it
stayed below, and "not yet measured" when the day has no readings yet. The station near
Livintai is set to read 20 % under the forecast, so the 2024 storm shows both a confirmed
and a not confirmed station.

| Threshold | Value | Source |
| --- | --- | --- |
| Wind confirmation | 15 m/s gusts | LHMT official criteria |
| Rail | 50°C | team assumption |
| Culvert water level, hazardous | 60 % of culvert height | team assumption |
| Culvert water level, severe | 80 % of culvert height | team assumption |
| Water level model | +6 % per mm of rain, 15 % drains per hour, at most 100 % | team assumption |

What the water level model means: steady rain of R mm per hour levels off at 40 × R %, so
rain of 1.5 mm per hour or less never reaches 60 %. Reaching 60 % takes about 15 mm in
3-5 hours, and 80 % about 20 mm in 2-7 hours. The official heavy rain criterion (15 mm
in 12 hours), spread evenly, stays at about 50 %, so a culvert alert needs heavier,
faster rain than a rain alert. In the scenarios: the local storm's 22 mm in 8 hours near
Kretinga reaches 81 % (severe). In the 2024 storm, the two inland culverts reach 93-100 %
(severe) and the coastal one 48 % (no alert). The heatwave stays under 20 %.

Sensor alerts have the same shape as `alerts.csv`: one per sensor, day and hazard, the
daily maximum as value, lead time 0 and `verified` false. They are merged with the
forecast alerts in memory, with a `source` column (forecast or sensor). A real system
would put the sensor rules into the alert engine.

## Priority rule

| Priority | Rule |
| --- | --- |
| Act now | Wind alert (any level) where trees can reach the wires |
| Prepare | Severe wind anywhere, or hazardous wind near forest (Zone 1 or 2) or where trees can reach the track, or any severe heat, rail, rain or culvert water alert |
| Watch | Any other alert |
| Normal | No alert, or only a rail alert that the rail sensor did not confirm |

A segment takes the most urgent priority of its alerts.

## Inspection rule

A segment is listed for inspection when a weather or sensor alert hits it on or after the day of
its last diagnostic run, and the next run (the next planned run, or the last run plus
14 days) cannot find the damage in time: it starts more than 2 days after the last alert
day, before the last alert day, or it is already overdue.

## Assumptions

- Weather thresholds are official criteria of the national weather service (LHMT).
- The 50°C rail rule is a team assumption.
- The diagnostic train interval of about two weeks is a stated assumption.
- Sensor readings are simulated sensor data. The culvert water level thresholds and
  model are team assumptions, the culvert locations are illustrative.
- Tree results are a screening and need field checks. Zone 3 means outside the 10 m
  forest buffer, not safe.

All tunable values, including the brand colours, are in `config.py`. The Streamlit theme
in `.streamlit/config.toml` repeats the brand colours, because Streamlit reads its theme
only from that file.

## Tests

```bash
uv run pytest
```
