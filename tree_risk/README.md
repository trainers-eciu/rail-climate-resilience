# Tree-fall risk layer: Vilnius–Klaipėda mainline

Team 🚂ers, ECIU × LTG climate resilience challenge. Owner: M.

A **screening** of where trees threaten the 25 kV overhead line on the
Vilnius–Klaipėda mainline. The line is cut into 1 km segments with stable IDs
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
4. **Tree can reach (final).** For every canopy cell ≥ 3 m tall, between 3 m
   (closer is track bed, so canopy there is model noise) and 50 m from the track, the tree **can reach** the line if `height ≥ distance to the track
   centreline` (+ `REACH_MARGIN_M`, default 0). A tree of height *h* at distance *d*
   can hit the track over a stretch of 2·√(h² − d²) around it. The union of those
   stretches is the "can reach" layer, and `reach_m` is its length per segment.
5. **Assets (final).** OSM `railway=level_crossing` / `railway=crossing` within
   25 m of the route, and traction substations within 2 km
   (`power=substation` + `substation=traction`, a name containing "trauk…", or
   operator LTG / "geležinkel…").

## Outputs (`output/`)

| File | What |
|---|---|
| `segments.geojson` | **Main shared file.** One LineString per 1 km segment, WGS84. |
| `hotspots.csv` | Top exact stretches. Final run: ranked on "tree can reach". Draft: Zone 1 (top 20) + Zone 2 (top 10). |
| `hotspots_forest_distance.csv` | Final run only: the draft-style Zone 1/2 ranking, for comparison. |
| `summary.csv` | Total length, km and % per zone (+ "can reach" in the final run). For the slides. |
| `assets.geojson` | Final run only: level crossings and traction substations, WGS84 points. |
| `corridor_forest_risk_map.png` | Static map for slides (inset = top hotspot). |
| `corridor_risk_map.html` | Interactive map: segments, zones, reach stretches, hotspots, assets, forest. |
| `routing_junction_check.png` | Routed line vs OSM tracks at each hub. |
| `route_legs.csv`, `hubs.geojson` | Leg lengths and hub km positions. |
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
| `tree_can_reach` | bool | *final:* true if any tree is at least as tall as its distance to the line |
| `reach_m` | float | *final:* metres of the segment a falling tree can reach |

### `hotspots.csv` columns

`rank, segment_id, km_start, km_end, zone, length_m, lat, lon, nearest_station`.
`segment_id`, `lat` and `lon` refer to the stretch midpoint. A stretch can run
past a segment boundary. In the final run `zone` is the worst OSM zone that the
stretch touches, and two extra columns are added: `max_tree_height_m` and
`min_tree_dist_m`.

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
| **A tree can reach the line** (canopy height ≥ distance) | **17.79** | **4.7 %** |

- "Can reach" covers 3.5× more track than Zone 1, and 98 of the 174
  "can reach" segments are in Zone 3. Most of the reach comes from **tree belts
  and trees that OSM does not map as forest**. The top two stretches (VK-078 and
  VK-174, ~300–380 m each) were checked against satellite imagery: both are lines of
  trees right along the track.
- Many reach stretches have their closest tree at 3–4 m (the cut-off). Those are
  edge-of-cutting trees, and the canopy model is least certain there.
- `assets.geojson`: 122 road level crossings and 199 pedestrian crossings on the
  route, but only **2 traction substations** (Linkaičiai VK-188, Tarvainiai VK-304),
  because OSM tags very few of them.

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
- "Distance to the line" uses the track centreline and ignores the wire height
  (~5.5–6.5 m). That overstates reach a little, which is conservative.
- The canopy model can also report height for non-tree objects (buildings, masts),
  and its typical error is a few metres.
- Only a handful of substations are tagged as traction substations in OSM, so
  `assets.geojson` is incomplete for substations. Ask LTG for the real list.
- The Zone 1/2 hotspots depend on how carefully OSM forest edges were drawn.
