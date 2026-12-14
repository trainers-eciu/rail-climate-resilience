"""Settings for the dashboard and its demo data generator"""

from pathlib import Path
from typing import Literal

DASHBOARD_DIR = Path(__file__).parent
DATA_DIR = DASHBOARD_DIR / "data"
# a file with this name in DATA_DIR marks the data as made up
DEMO_MARKER_FILE = "DEMO_DATA"
# a file with this name in DATA_DIR marks the weather files as simulated, not a forecast
SIMULATED_WEATHER_MARKER_FILE = "SIMULATED_WEATHER"
# a file with this name marks the weather files as a replay of a past forecast, its text
# names the event and is shown in the banner
REPLAY_MARKER_FILE = "REPLAY"
# a file with this name marks only the diagnostic run log as made up
DEMO_RUN_LOG_MARKER_FILE = "DEMO_RUN_LOG"

SEGMENT_ID_FORMAT = "VK-{:03d}"
TIMEZONE = "Europe/Vilnius"

# alert levels used in alerts.csv
HAZARDOUS_LEVEL = 2
SEVERE_LEVEL = 3

# official weather criteria, used for the chart lines and the demo alerts
HEAT_DAY_C = 30.0
HEATWAVE_MIN_DAYS = 3
GUST_HAZARDOUS_MS = 15.0
GUST_SEVERE_INLAND_MS = 24.0
GUST_SEVERE_COASTAL_MS = 28.0
RAIN_HAZARDOUS_MM_12H = 15.0
RAIN_SEVERE_MM_12H = 50.0
# team assumption, not an official criterion
RAIL_SPEED_LIMIT_C = 50.0
# rail model uncertainty in full sun, from the weather calibration note
RAIL_UNCERTAINTY_C = 3.0

# diagnostic train interval, about two weeks (stated assumption)
DIAGNOSTIC_INTERVAL_DAYS = 14
# a hit segment needs its own inspection if the next run is more than this after the event
INSPECTION_MARGIN_DAYS = 2

# layer names in sensitivity.csv, as the tree-fall layer writes them
SENSITIVITY_WIRE_LAYER = "wire"
SENSITIVITY_TRACK_LAYER = "track"

# hours of forecast shown in the charts, counted from the forecast run
FORECAST_WINDOW_H = 72

# brand palette
BRAND_RED = "#F8423A"
BRAND_DARK_CHERRY = "#621244"
BRAND_VIOLET = "#9063CD"
BRAND_LILAC = "#CCAED0"
BRAND_GREY = "#D0D3D4"
BRAND_BLACK = "#000000"
# darker grey derived from the brand grey, readable as text on white
MUTED_GREY = "#5F6366"

# colour-blind safe status and data colours (Okabe-Ito), used next to the brand colours
STATUS_ORANGE = "#E69F00"
STATUS_YELLOW = "#F0E442"
DATA_GREEN = "#009E73"
DATA_LIGHT_GREEN = "#8FD1B8"
DATA_BLUE = "#0072B2"

# priority from urgent to calm, a warning scale that starts at the brand red. Neighbours
# differ in lightness and line width, so the map also reads for colour-blind viewers
PRIORITY_COLOURS = {
    "Act now": BRAND_RED,
    "Prepare": STATUS_ORANGE,
    "Watch": STATUS_YELLOW,
    "Normal": MUTED_GREY,
}
PRIORITY_LINE_WEIGHTS = {"Act now": 7, "Prepare": 5, "Watch": 4, "Normal": 2}
# dark outline under the priority lines, so light colours stay visible on the basemap
CASING_COLOUR = "#333333"
CASING_EXTRA_WEIGHT = 2
# Streamlit colour names for the priority labels, recoloured in .streamlit/config.toml
BadgeColour = Literal["red", "orange", "yellow", "gray"]
PRIORITY_BADGE_COLOURS: dict[str, BadgeColour] = {
    "Act now": "red",
    "Prepare": "orange",
    "Watch": "yellow",
    "Normal": "gray",
}

# extra map layers have their own colours and a dashed line, so they never look like a
# priority level
REACH_WIRE_COLOUR = BRAND_VIOLET
REACH_TRACK_COLOUR = BRAND_DARK_CHERRY
ZONE_COLOURS = {1: DATA_GREEN, 2: DATA_LIGHT_GREEN}
HOTSPOT_COLOUR = BRAND_VIOLET
FORECAST_POINT_COLOUR = DATA_BLUE
ASSET_COLOUR = BRAND_BLACK
LAYER_LINE_WEIGHT = 5
# the track line under all layers, always shown, same look as a Normal stretch
TRACK_COLOUR = MUTED_GREY
TRACK_LINE_WEIGHT = 2
# line opacity on the map, Normal priority stretches are fully transparent instead
LINE_OPACITY = 0.9
LAYER_DASH = "8 6"

# calm basemap first, OpenStreetMap as a switchable alternative
BASEMAPS = {
    "Greyscale": "Esri.WorldGrayCanvas",
    "Colour": "OpenStreetMap",
}
MAP_HEIGHT_PX = 550
# space around the whole line in the start view, so both ends stay in sight
MAP_PADDING_PX = 30
# smallest zoom step, finer than whole levels so the start view fits the line tightly
MAP_ZOOM_STEP = 0.25
# legend distance from the map bottom on phones, above the map credits that wrap there
NARROW_LEGEND_BOTTOM_PX = 50
# the layer box stays open on maps at least this large, smaller maps (phones) fold it into
# its button. At 12 px the open box is about 240x200 px, about a tenth of a laptop map
LAYER_BOX_FONT_PX = 12
LAYER_BOX_OPEN_MIN_WIDTH_PX = 600
LAYER_BOX_OPEN_MIN_HEIGHT_PX = 450
# relative widths of the five top metrics, the last one holds a km range and needs more room
METRIC_COLUMN_WIDTHS = [1, 1, 1, 1, 1.8]
# tab labels, larger and bolder than body text so the tabs stand out as navigation
TAB_FONT_SIZE_REM = 1.2
TAB_FONT_WEIGHT = 600
TAB_GAP_REM = 1.5
TAB_UNDERLINE_COLOUR = BRAND_GREY
# screens up to this width count as phones (Streamlit stacks its columns below it too)
NARROW_MAX_WIDTH_PX = 640
# smaller title, tabs and metrics on phones, so the first screen shows more than headers
NARROW_TITLE_SIZE_REM = 1.8
NARROW_TAB_FONT_SIZE_REM = 1.0
NARROW_TAB_GAP_REM = 0.8
NARROW_METRIC_VALUE_SIZE_REM = 1.5
# zoom level when a problem stretch is shown on the map
FOCUS_ZOOM = 14
FOCUS_COLOUR = BRAND_RED
FOCUS_OUTLINE_COLOUR = BRAND_BLACK
CHART_COLOURS = {
    "air": MUTED_GREY,
    "rail": BRAND_RED,
    # brand red at low opacity, for the rail model range
    "rail_band": "rgba(248, 66, 58, 0.15)",
    "gust": BRAND_VIOLET,
    "threshold": BRAND_BLACK,
    "assumption": BRAND_DARK_CHERRY,
}

# most cards shown in the Actions tab, the full list is in the table below them
MAX_ACTION_CARDS = 12
# stretches longer than this get no midpoint coordinate or OpenStreetMap link on their card
MAX_STRETCH_KM_FOR_POINT = 20

# scenarios the app can switch between: label -> folder in DATA_DIR, the first is the default
SCENARIOS = {
    "Local storm (simulated)": "local_storm",
    "Storm July 2024": "storm_2024",
    "Heatwave June 2026": "heatwave_2026",
}

# demo data: real tree-fall output for every scenario
DEMO_TREE_SOURCE_DIR = DASHBOARD_DIR.parent / "tree_risk" / "output"
# real weather replays: folder -> (snapshot folder, banner text)
WEATHER_SNAPSHOTS_DIR = DASHBOARD_DIR.parent / "weather" / "snapshots"
DEMO_REPLAYS = {
    "storm_2024": (
        "replay_storm_2024",
        "Replay of the 28-29 July 2024 storm, as forecast on 27 July 2024 at 06:00",
    ),
    "heatwave_2026": (
        "replay_heatwave_2026",
        (
            "Replay of the 27 June to 1 July 2026 heatwave, as forecast on 26 June 2026 at "
            "06:00. Later forecasts kept the rail just under 50°C (highest 47.8°C), so the "
            "rail alerts shown here turned out to be a false alarm"
        ),
    ),
}
# simulated local storm: forecast run and length
DEMO_FORECAST_RUN = "2026-07-20T06:00:00+03:00"
DEMO_FORECAST_HOURS = 72

# a file with this name marks the sensor files as simulated sensor data
SIMULATED_SENSORS_MARKER_FILE = "SIMULATED_SENSORS"

# three fixed moments per scenario: before the event (the forecast run), at its peak and
# after it. Every snapshot uses the same forecast, only "now" moves
SNAPSHOT_LABELS = ["Before", "During", "After"]
SNAPSHOTS = {
    "local_storm": {
        "Before": "2026-07-20T06:00:00+03:00",
        "During": "2026-07-21T16:00:00+03:00",
        "After": "2026-07-22T18:00:00+03:00",
    },
    "storm_2024": {
        "Before": "2024-07-27T06:00:00+03:00",
        "During": "2024-07-29T16:00:00+03:00",
        "After": "2024-07-30T18:00:00+03:00",
    },
    "heatwave_2026": {
        "Before": "2026-06-26T06:00:00+03:00",
        "During": "2026-06-29T14:00:00+03:00",
        "After": "2026-07-01T18:00:00+03:00",
    },
}

# sensor confirmation: a forecast alert counts as confirmed when the sensor reaches the
# alert strength that day. Wind uses the hazardous level, because a wind alert on a
# wire-reach stretch is Act now at any level
SENSOR_CONFIRM_THRESHOLDS = {
    "wind": GUST_HAZARDOUS_MS,
    "rail": RAIL_SPEED_LIMIT_C,
}
CONFIRMED = "confirmed by sensor"
NOT_CONFIRMED = "not confirmed by sensor"
NOT_YET_MEASURED = "not yet measured"
# culvert water level as a share of the culvert height (team assumption)
WATER_HAZARDOUS_PCT = 60.0
WATER_SEVERE_PCT = 80.0
# water level bucket (team assumption): each mm of rain raises the level, and a fixed
# share of the water drains away every hour
WATER_GAIN_PCT_PER_MM = 6.0
WATER_DRAIN_SHARE_PER_H = 0.15
WATER_MAX_PCT = 100.0
# sensors read once per hour
SENSOR_READING_INTERVAL_H = 1
SENSOR_UNITS = {"wind": "m/s", "rail": "°C", "water": "%"}
SENSOR_TYPE_LABELS = {
    "wind": "Weather station (gusts)",
    "rail": "Rail temperature sensor",
    "water": "Culvert water level sensor",
}
# hours of readings in the small chart of a sensor popup
SENSOR_SPARKLINE_H = 24
SENSOR_ICONS = {"wind": "💨", "rail": "🌡️", "water": "💧"}
SENSOR_COLOUR = DATA_BLUE

# simulated sensors: (sensor_id, type, segment_id, FMEA row, roadmap phase, wind factor).
# Wind stations stand at the two top tree hotspots. The station near Livintai reads 20 %
# under the forecast, so it shows a forecast alert that is not confirmed. Rail sensors
# stand on open stretches (no forest nearby, no tree reach), one on the stretch of the
# heatwave rail alert. Culverts are hand-picked illustrative locations in the rain areas
DEMO_SENSORS = [
    ("WS-1", "wind", "VK-078", "F-01", "2030-2040", 0.8),
    ("WS-2", "wind", "VK-372", "F-01", "2030-2040", 1.05),
    ("RT-1", "rail", "VK-034", "F-04", "2030-2040", 1.0),
    ("RT-2", "rail", "VK-089", "F-04", "2030-2040", 1.0),
    ("RT-3", "rail", "VK-311", "F-04", "2030-2040", 1.0),
    ("WL-1", "water", "VK-170", "F-07", "pilot", 1.0),
    ("WL-2", "water", "VK-195", "F-07", "pilot", 1.0),
    ("WL-3", "water", "VK-350", "F-07", "pilot", 1.0),
]
SENSOR_SEED = 7
# sensor noise (standard deviation), well inside the ±3°C rail model range
SENSOR_NOISE = {"wind": 0.5, "rail": 0.5, "water": 0.0}
# in the real replays the rail sensors follow the observed outcome: the forecast rail
# curve is scaled to the highest rail estimate from the weather that really happened
OBSERVED_RAIL_FILE = "rail_sensitivity.csv"
OBSERVED_RAIL_CASE = "central"
