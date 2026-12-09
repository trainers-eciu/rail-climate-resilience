"""Settings for the dashboard and its demo data generator"""

from pathlib import Path

DASHBOARD_DIR = Path(__file__).parent
DATA_DIR = DASHBOARD_DIR / "data"
# a file with this name in DATA_DIR marks the data as made up
DEMO_MARKER_FILE = "DEMO_DATA"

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

# diagnostic train interval, about two weeks (stated assumption)
DIAGNOSTIC_INTERVAL_DAYS = 14
# a hit segment needs its own inspection if the next run is more than this after the event
INSPECTION_MARGIN_DAYS = 2

# priority colours from the seaborn colorblind palette, line width grows with urgency
PRIORITY_COLOURS = {
    "Act now": "#d55e00",
    "Prepare": "#ece133",
    "Watch": "#0173b2",
    "Normal": "#949494",
}
PRIORITY_LINE_WEIGHTS = {"Act now": 8, "Prepare": 6, "Watch": 5, "Normal": 3}
ZONE_COLOURS = {1: "#d55e00", 2: "#ece133", 3: "#949494"}
REACH_WIRE_COLOUR = "#cc78bc"
REACH_TRACK_COLOUR = "#029e73"
MAP_HEIGHT_PX = 550

# demo data: fixed seed and forecast time, so every run writes the same files
DEMO_SEED = 42
DEMO_FORECAST_RUN = "2026-07-20T06:00:00+03:00"
DEMO_FORECAST_HOURS = 72
# spacing of the demo forecast points along the line
DEMO_POINT_SPACING_KM = 20
# stand-in geometry and places, copied once from the tree-fall layer output
DEMO_SOURCE_DIR = DASHBOARD_DIR.parent / "tree_risk" / "output"
