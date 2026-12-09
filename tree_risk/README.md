# Tree-fall risk layer: Vilnius–Klaipėda mainline

A **screening** of where trees threaten the 25 kV overhead line of a railway line,
here the Vilnius–Klaipėda mainline. The line is cut into 1 km segments with stable IDs
(`VK-000` … `VK-376`) that the weather/alert engine (S) and the dashboard (L)
join on.

> **Screening only.** OSM forest outlines are rough and the canopy model has
> metre-level errors and older imagery. Every Zone 1 / "can reach" stretch needs
> a field check before any felling. Zone 3 means "outside the 10 m buffer", not "safe".

## How to run

From the repo root (see the root README for setup):

```bash
uv run python tree_risk/run.py               # full (final) run: forest zones + canopy height + assets
uv run python tree_risk/run.py --draft       # forest-distance method only, ~4 min, no canopy download
uv run python tree_risk/run.py --redownload  # fetch a fresh OSM extract first
uv run pytest tree_risk                      # tests
```

- The first run downloads the OSM extract (~225 MB) to `tree_risk/data/`. The final
  run also reads ~2–3 GB of canopy-height tile strips and caches them in
  `tree_risk/data/canopy_cache/` (~18 MB; the full canopy pass took ~20 min with 12
  threads). Reruns use the cache and take a few minutes. `data/` is git-ignored.
- Tested with Python 3.12 and GDAL 3.12 on Linux.
- All settings (segment ID format, zone distances, hub stations, routing
  weights, canopy parameters) are in **`config.py`**.

## Data sources

| Data | Source | Date / version | Licence |
|---|---|---|---|
| Railways, forest/wood, level crossings, substations | OpenStreetMap, Geofabrik extract `lithuania-latest.osm.pbf` (resolved to `lithuania-261207.osm.pbf`) | **OSM snapshot 2026-12-07**, downloaded 2026-12-08. Saved in `data/download_info.json` and `output/osm_download_info.json`. | ODbL 1.0, © OpenStreetMap contributors |
| Canopy height (final phase) | Meta / WRI High Resolution Canopy Height Maps v1 (Tolan et al. 2024), AWS `dataforgood-fb-data` | Imagery mostly 2009–2020 (varies by tile) | CC BY 4.0 |
| Basemaps (maps only) | Esri World Gray Canvas / Topo / Imagery, OpenStreetMap tiles | n/a | credit shown on maps |

The Geofabrik file changes daily. `run.py` saves the snapshot date with every run,
and `--redownload` refreshes it.

**Why the canopy dataset is Meta/WRI and not ETH:** ETH's Global Canopy Height
map has 10 m pixels, which is coarser than the 6 m and 10 m distances being tested.
Meta/WRI is ~1 m nominal (0.67 m on the ground at this latitude), and both are CC BY 4.0.
Its catch is age: the imagery predates the current electrification clearing, so
stretches already cleared since then will still show as "can reach".

## Method

1. **Route.** All `railway=rail` ways are loaded into a graph. Running lines
   (no `service=*` tag) are preferred: `usage=main` costs ×1, other lines ×1.5,
   `electrified=no` another ×1.5, and station tracks (`service=yard/siding/spur/crossover`)
   ×10. The shortest path runs through the hub stations in order. Kretinga is
   not forced (see `ROUTE_VIA`) but the route passes 15 m from it.
   `output/routing_junction_check.png` shows every hub for a visual check.
2. **Forest zones.** `landuse=forest` and `natural=wood` polygons within 500 m.
   The track centreline is split into Zone 1 (≤ 6 m from forest), Zone 2 (6–10 m)
   and Zone 3 (outside the 10 m buffer). All work is in EPSG:3346 (metres).
   Zones are kept as exact stretches along the track (km from Vilnius), so the zone
   lengths add up to the route length.
3. **Segments.** 1 km from the Vilnius end. The last segment is shorter.
4. **Tree can reach (final).** Every canopy cell ≥ 3 m tall, between 3 m (closer
   is track bed, so canopy there is model noise) and 50 m from the track centreline,
   is a tree of height *h* at horizontal distance *d*. Two layers:
   - **Track:** the tree can reach the track if `h ≥ d` (+ `REACH_MARGIN_M`, default
     0). It can hit a stretch of 2·√(h² − d²) around it. Fields `tree_can_reach`, `reach_m`.
   - **Contact wire (headline):** the wire hangs `CONTACT_WIRE_HEIGHT_M = 5.5` m above
     the rails (the lowest height, so conservative). The tree reaches it if
     `h ≥ √(d² + 5.5²)`, over a stretch of 2·√(h² − d² − 5.5²). Fields
     `tree_can_reach_wire`, `reach_wire_m`. `hotspots.csv` is ranked on this layer.

   The union of those stretches is each layer; per segment it is cut to the segment.
5. **Sensitivity (final).** Both layers are recomputed for every minimum distance
   in {3, 4, 5} m × minimum height in {3, 5} m (`output/sensitivity.csv`). The main
   outputs use 3 m / 3 m, and the headline is given as the range over the grid.
6. **Hotspot places.** `location` names the OSM `railway=station`/`halt` on each side
   of the stretch (within 300 m of the route, not only the 8 hubs) and the nearest
   settlement (`place=city/town/village/hamlet`), e.g. "between Kaišiadorys and
   Gaižiūnai, near Livintai". `reason` says why it is listed: `reach_wire`,
   `reach_track`, `zone1` or `zone2`.
7. **Assets (final).** OSM `railway=level_crossing` / `railway=crossing` within
   25 m of the route, and traction substations within 2 km (`power=substation` +
   `substation=traction`, or a name / operator tag matching the patterns in
   `config.py`).

## Outputs (`output/`)

| File | What |
|---|---|
| `segments.geojson` | **Main shared file.** One LineString per 1 km segment, WGS84. |
| `hotspots.csv` | Top exact stretches. Final run: top 20 on "a tree can reach the contact wire". Draft: Zone 1 (top 20) + Zone 2 (top 10). |
| `hotspots_forest_distance.csv` | Final run only: the draft-style Zone 1/2 ranking, for comparison. |
| `summary.csv` | Total length, km and % per zone, plus both "can reach" layers in the final run. For the slides. |
| `sensitivity.csv` | Final run only: "can reach" per cut-off combination and layer. Columns `min_dist_m, min_height_m, layer, reach_km, reach_pct, n_segments, top5_segment_ids`. |
| `assets.geojson` | Final run only: level crossings and traction substations, WGS84 points. |
| `corridor_forest_risk_map.png` | Static map for slides: colour-blind-safe colours, numbered top 10 hotspots, zoom and caption for #1. |
| `corridor_risk_map.html` | Interactive map: segments, zones, reach stretches, hotspots, assets, forest. |
| `routing_junction_check.png` | Routed line vs OSM tracks at each hub. |
| `route_legs.csv`, `hubs.geojson` | Leg lengths; hub stations with `station, km` (the dashboard uses these for place names). |
| `run_info.json`, `osm_download_info.json`, `canopy_dataset.json` | Provenance. |

### `segments.geojson` fields

| Field | Type | Meaning |
|---|---|---|
| `segment_id` | text | `VK-000` … (km index from Vilnius, 3 digits). Format set in `config.SEGMENT_ID_FORMAT`. |
| `km_start`, `km_end` | float | distance from Vilnius along the routed track |
| `length_m` | float | segment length (1000 except the last) |
| `zone1_m` | float | metres of track within 6 m of forest |
| `zone2_m` | float | metres 6–10 m from forest |
| `zone3_m` | float | metres outside the 10 m buffer |
| `worst_zone` | int | 1, 2 or 3: the worst zone present in the segment |
| `min_forest_dist_m` | float | closest distance from the segment to OSM forest/wood. **Capped at 500** (= no forest within 500 m). |
| `nearest_station` | text | nearest of the 8 hub stations, measured along the track |
| `max_tree_height_m` | float | *final:* tallest canopy cell within 50 m of the segment |
| `tree_can_reach` | bool | *final:* true if a tree is at least as tall as its distance to the track |
| `reach_m` | float | *final:* metres of the segment's track a falling tree can reach |
| `tree_can_reach_wire` | bool | *final:* true if a tree can reach the contact wire (5.5 m above the rails) |
| `reach_wire_m` | float | *final:* metres of the segment's contact wire a falling tree can reach (≤ `reach_m`) |

### `hotspots.csv` columns

`rank, segment_id, km_start, km_end, zone, length_m, lat, lon, nearest_station,
location, reason`. `segment_id`, `lat`, `lon` and `location` refer to the stretch
midpoint. A stretch can run past a segment boundary. In the final run `zone` is the
worst OSM zone that the stretch touches, and two extra columns are added:
`max_tree_height_m` and `min_tree_dist_m` (horizontal distance to the track).

**A `reach_wire` hotspot in Zone 3 is a finding, not an error.** It is a line of trees
along the track that OSM does not map as forest, so only the canopy data sees it.

### `assets.geojson` fields

`asset_type` (`level_crossing`, `pedestrian_crossing`, `traction_substation`),
`osm_id` (`node/…`, `way/…`), `name`, `segment_id`, `km`, `dist_to_track_m`,
`nearest_station`, `operator`, `voltage`, `substation`.

## Results (final run, OSM snapshot 2026-12-07)

Routed length **376.5 km** (legs in `output/route_legs.csv`). There are no gap bridges, and
~1 km of station tracks is used at Vilnius, Radviliškis and Klaipėda.

| | km | % of route |
|---|---:|---:|
| Zone 1: within 6 m of forest | 5.14 | 1.4 % |
| Zone 2: 6–10 m from forest | 26.09 | 6.9 % |
| Zone 3: outside the 10 m buffer | 345.31 | 91.7 % |
| A tree can reach the track (height ≥ distance) | 17.79 | 4.7 % |
| **A tree can reach the contact wire (5.5 m)** | **12.03** | **3.2 %** |

Over the sensitivity grid (minimum distance 3–5 m × minimum height 3–5 m):

- **contact wire: 11.96–12.03 km (3.18–3.20 %)**
- track: 17.57–17.79 km (4.67–4.72 %)

The range is narrow because the reach is carried by tall trees. A crown that touches
the 3 m cut-off also covers cells at 4–6 m, which still reach, and trees of 3–5 m
hardly ever reach the wire anyway. The same top 5 segments lead in every combination.

- The wire layer flags 142 segments, 77 of them in Zone 3: most of the risk is in
  **tree belts and single trees that OSM does not map as forest**. Hotspot #1 (VK-078,
  between Kaišiadorys and Gaižiūnai) and the VK-173–175 stretches near Baisogala were
  checked on satellite imagery: both are lines of trees right next to the track.
- 4 of the top 20 wire hotspots have their closest tree at the 3 m cut-off.
- `assets.geojson`: 122 road level crossings, 199 pedestrian crossings and only
  **2 traction substations** (VK-188, VK-304).

## Fixes made to the original notebook (Part 1)

1. **Route checked.** The free shapefile layers have no `service` column, so the old
   filter did nothing. They are no longer available at the old URL either. The
   pipeline now reads the full `.osm.pbf`. Leg lengths are printed and checked
   against ~376 km, and the run warns if the hubs are out of order or the route
   overlaps itself. Two routing errors were found and fixed:
   - **Radviliškis:** the southern approach only reaches the station through
     yard-tagged tracks. Dropping those sent the route on a ~70 km loop via Šiauliai
     (449 km in total). Station tracks are now allowed at a ×10 cost. A penalty on
     `electrified=no` then moves the route off an unwired bypass along the yard's edge.
   - **Kretinga:** the station node sits on a side track. Forcing the route through
     it made the route reverse ~0.4 km, so Kretinga is now a label hub only.
2. **10 m everywhere.** The old 12 m variable name and the "6–12 m / >12 m" web labels are gone.
3. **Basemap credit restored.** `attribution=""` was removed.
4. **No hard-coded "376 km".** The title uses the computed length.
5. **Dead code removed:** Overpass/`POSTPASS_ENDPOINTS`, duplicate imports, and
   `!pip`. Packages are in the repo's `pyproject.toml` / `uv.lock`.
6. **Download date recorded** (see Data sources).
7. **Forest tags checked.** The PBF has 4,259 polygons tagged `natural=wood` but not
   `landuse=forest`. Within 500 m of the line, 36 such polygons are now included.
   (Geofabrik's free layer already merged woods into its `forest` class, so the old
   notebook probably counted them too. Now it is explicit.)

## Known limits

- The route follows **one OSM track** of a double-track line. The other track is
  ~4–5 m away, so on that side trees are slightly closer to the second line's
  wires than computed. To be conservative, set `REACH_MARGIN_M` to a negative value
  (e.g. −2.5), or compute per track later.
- Distances are measured from the track centreline. The wire layer adds the 5.5 m
  wire height but ignores sideways offset of the wire and the sag between masts.
- The canopy model can also report height for non-tree objects (buildings, masts),
  and its typical error is a few metres.
- Open data limit: only 2 traction substations are tagged in OSM, so
  `assets.geojson` is incomplete for substations.
- The Zone 1/2 hotspots depend on how carefully OSM forest edges were drawn.
