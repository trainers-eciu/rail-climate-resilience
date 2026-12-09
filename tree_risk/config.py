"""All tunable constants for the tree-fall risk layer live here."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"
CANOPY_CACHE_DIR = DATA_DIR / "canopy_cache"

# ---------------------------------------------------------------- data source
# Geofabrik Lithuania extract (full OSM tags). The free shapefile layers were
# dropped because they carry no `service`/`usage` tags (needed to keep yards and
# sidings out of the route) and no power substations (needed for assets.geojson).
GEOFABRIK_PBF_URL = "https://download.geofabrik.de/europe/lithuania-latest.osm.pbf"
PBF_PATH = DATA_DIR / "lithuania-latest.osm.pbf"
DOWNLOAD_INFO_PATH = DATA_DIR / "download_info.json"  # records the download date

# ---------------------------------------------------------------- CRS
CALC_CRS = "EPSG:3346"  # LKS94 / Lithuania TM, metres: all computation
EXPORT_CRS = "EPSG:4326"  # WGS84: all shared files

# ---------------------------------------------------------------- segments
# Segment ID format. If you change it, tell S and L (they join on segment_id).
LINE_PREFIX = "VK"
SEGMENT_ID_FORMAT = "{prefix}-{index:03d}"
SEGMENT_LENGTH_M = 1000.0


def segment_id(index: int) -> str:
    return SEGMENT_ID_FORMAT.format(prefix=LINE_PREFIX, index=index)


# ---------------------------------------------------------------- route
# The 8 hub stations, Vilnius end first. Coordinates (lon, lat) are the OSM
# railway=station nodes, so they sit on the station tracks.
HUB_STATIONS = {
    "Vilnius": (25.28476, 54.66988),
    "Kaišiadorys": (24.46072, 54.86321),
    "Radviliškis": (23.53648, 55.80558),
    "Šiauliai": (23.31391, 55.92307),
    "Telšiai": (22.25155, 55.99284),
    "Plungė": (21.85211, 55.91930),
    "Kretinga": (21.22945, 55.88688),
    "Klaipėda": (21.13579, 55.72111),
}
# The route is forced through these hubs, in order. Kretinga is left out on
# purpose: its station node sits on a side track, and forcing it made the route
# reverse ~0.4 km in the station. Without it the route passes 15 m from the node.
ROUTE_VIA = [
    "Vilnius",
    "Kaišiadorys",
    "Radviliškis",
    "Šiauliai",
    "Telšiai",
    "Plungė",
    "Klaipėda",
]
EXPECTED_ROUTE_KM = 376.0  # only used as a sanity check, never printed as a result
ROUTE_KM_TOLERANCE = 0.03  # warn if the routed length is off by more than 3 %

# Graph weights (multiply the edge length). Running lines tagged usage=main are
# preferred over branches. Station tracks (service=yard/siding/spur/crossover)
# stay in the graph but cost 10x, so they are only used where a junction station
# cannot be crossed otherwise (e.g. the southern approach into Radviliškis).
# Where parallel tracks exist, tracks tagged electrified=no also cost more, so the
# route follows the wired tracks (e.g. through Radviliškis yard instead of the
# unwired bypass along its edge). Parts of the line still being electrified are
# all electrified=no, so this only matters where there is a choice.
NON_MAIN_WEIGHT = 1.5
NON_ELECTRIFIED_WEIGHT = 1.5
SERVICE_WEIGHT = 10.0
SNAP_TOLERANCE_M = 2.0  # merge vertices closer than this (OSM rounding)
GAP_BRIDGE_M = 250.0  # last-resort bridge across mapping gaps...
GAP_BRIDGE_WEIGHT = 40.0  # ...heavily penalised; any bridge used is reported

# ---------------------------------------------------------------- forest zones
FOREST_FILTER = "landuse = 'forest' OR \"natural\" = 'wood'"
FOREST_SEARCH_M = (
    500.0  # forest loaded within this distance; also the cap of min_forest_dist_m
)
ZONE1_M = 6.0  # Zone 1: track within 6 m of forest
ZONE2_M = 10.0  # Zone 2: 6-10 m; Zone 3: outside the 10 m buffer
HOTSPOTS_ZONE1 = 20  # top N Zone 1 stretches in hotspots
HOTSPOTS_ZONE2 = 10  # plus top N Zone 2 stretches

# ---------------------------------------------------------------- canopy height
# Meta / WRI High Resolution Canopy Height (Tolan et al. 2024), CC BY 4.0,
# ~1 m nominal (0.67 m ground pixel at 55-56 N), EPSG:3857 quadkey tiles on AWS.
CANOPY_TILES_URL = "https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float/tiles.geojson"
CANOPY_TILE_URL = "https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float/chm/{tile}.tif"
CANOPY_RES_M = 1.0  # resampling grid in EPSG:3346
# Look for trees this far from the track (no tree here is taller).
CANOPY_SEARCH_M = 50.0
# Main cut-offs. Canopy below MIN_TREE_HEIGHT_M is shrubs / noise; canopy closer than
# MIN_TREE_DIST_M to the centreline is track bed, so model noise.
MIN_TREE_HEIGHT_M = 3.0
MIN_TREE_DIST_M = 3.0
# Extra safety distance: a tree reaches if height >= distance + margin (track layer).
REACH_MARGIN_M = 0.0
# Lowest contact-wire height above the rails (conservative). A tree at horizontal
# distance d reaches the wire if height >= sqrt(d^2 + CONTACT_WIRE_HEIGHT_M^2).
CONTACT_WIRE_HEIGHT_M = 5.5
# Sensitivity run: "can reach" for every combination of these cut-offs.
SENSITIVITY_MIN_DIST_M = (3.0, 4.0, 5.0)
SENSITIVITY_MIN_HEIGHT_M = (3.0, 5.0)
CANOPY_WORKERS = 12  # parallel tile reads

# ---------------------------------------------------------------- hotspot places
STATION_MAX_DIST_M = 300.0  # OSM railway=station/halt this close to the route
SETTLEMENT_CLASSES = ("city", "town", "village", "hamlet")
HOTSPOTS_ON_MAP = 10  # numbered markers on the static map

# ---------------------------------------------------------------- assets
ASSET_CROSSING_MAX_M = 25.0  # level crossings must lie on the route
ASSET_SUBSTATION_MAX_M = 2000.0
# Substations count as traction substations if tagged substation=traction, or if
# their name or operator tag matches these (case-insensitive regex, OSM values).
TRACTION_NAME_PATTERN = "trauk"  # Lithuanian "traukos pastotė" = traction substation
TRACTION_OPERATOR_PATTERN = "LTG|geležinkel"  # national railway operator tag
