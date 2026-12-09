"""All tunable numbers, paths and alert thresholds of the weather and alert engine"""

from dataclasses import dataclass
from pathlib import Path

WEATHER_DIR = Path(__file__).resolve().parent
REPO_DIR = WEATHER_DIR.parent
OUTPUT_DIR = WEATHER_DIR / "output"
DEMO_OUTPUT_DIR = OUTPUT_DIR / "demo"

# --- line and segments ---

# shared segment file from the tree-fall layer, used as soon as it exists
SEGMENTS_PATH = REPO_DIR / "tree_risk" / "output" / "segments.geojson"
SEGMENT_ID_COLUMN = "segment_id"
# segment ID format, shared with the other parts: VK-000 (Vilnius) to VK-376 (Klaipėda)
SEGMENT_ID_PREFIX = "VK-"
SEGMENT_ID_DIGITS = 3
LINE_LENGTH_KM = 376.5
SEGMENT_LENGTH_KM = 1.0

# metric CRS for distances and centroids, WGS84 for everything shared
METRIC_CRS = "EPSG:3346"
SHARED_CRS = "EPSG:4326"

# hub stations from Vilnius to Klaipėda as (lat, lon), WGS84, snapped to the track
# (same points as the tree-fall layer's hubs.geojson)
HUB_STATIONS = {
    "Vilnius": (54.66988, 25.28476),
    "Kaišiadorys": (54.86321, 24.46072),
    "Radviliškis": (55.80558, 23.53648),
    "Šiauliai": (55.92307, 23.31391),
    "Telšiai": (55.99284, 22.25155),
    "Plungė": (55.91930, 21.85211),
    "Kretinga": (55.88688, 21.22945),
    "Klaipėda": (55.72111, 21.13579),
}
# target spacing of forecast points along the line
POINT_SPACING_KM = 20.0

# points west of this longitude lie in Kretinga district, Klaipėda district or Klaipėda
# city (coastal wind threshold). Approximate boundary on the line, a team assumption:
# a point wrongly marked inland gets the lower, more cautious threshold
COASTAL_WEST_OF_LON = 21.5

# --- forecast ---

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
# German weather service model (high-resolution over Europe), used for live forecasts and
# replays alike, because its archive of past forecasts includes wind gusts
WEATHER_MODEL = "icon_seamless"
HOURLY_VARIABLES = [
    "temperature_2m",
    "wind_speed_10m",
    "wind_gusts_10m",
    "precipitation",
    "shortwave_radiation",
]
TIMEZONE = "Europe/Vilnius"
# the 3-day heat rule needs whole days beyond 72 h, so fetch 7 days
FORECAST_DAYS = 7
# past days fetched too, only to count hot days in a row for a heatwave already under way
PAST_DAYS = 2
# all other rules look at the next 72 h only
ALERT_WINDOW_H = 72
REQUEST_TIMEOUT_S = 30

# --- replay of real past events ---

# archive of past forecasts: "<variable>_previous_dayN" is the value forecast N x 24 h earlier
OPEN_METEO_PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
# oldest forecast fetched from the archive, in days before the forecast hour (days 1 to 3
# cover the 72 h window, later days only help count a 3-day heatwave)
REPLAY_MAX_LEAD_DAYS = 6
# independent check of what an event reached: ERA5 reanalysis (European weather service,
# hourly, about 25 km grid), a different source than the forecast model
OPEN_METEO_REANALYSIS_URL = "https://archive-api.open-meteo.com/v1/archive"
REANALYSIS_MODEL = "era5"
# the archive answers slowly, so it gets a longer timeout and one request per point
REPLAY_REQUEST_TIMEOUT_S = 120
# local hour of each replayed forecast morning
REPLAY_ISSUE_HOUR = 6
# first replayed morning, in days before the event starts
REPLAY_DAYS_BEFORE = 5
# the dashboard snapshot shows the forecast from this many days before the event's peak
REPLAY_SNAPSHOT_DAYS_BEFORE_PEAK = 2
SNAPSHOTS_DIR = WEATHER_DIR / "snapshots"


@dataclass(frozen=True)
class ReplayEvent:
    """A real past event: first and last day (local dates), hazards to check, chart point"""

    first_day: str
    last_day: str
    hazards: list[str]
    example_point: str
    title: str


# real events to replay
REPLAY_EVENTS = {
    "heatwave_2026": ReplayEvent(
        first_day="2026-06-27",
        last_day="2026-07-01",
        hazards=["heat", "rail"],
        example_point="Radviliškis",
        title="June-July 2026 heatwave",
    ),
    "storm_2024": ReplayEvent(
        first_day="2024-07-28",
        last_day="2024-07-29",
        hazards=["wind", "rain"],
        example_point="Šiauliai",
        title="July 2024 storm",
    ),
}

# --- rail temperature model: T_rail = T_air + (1 - R) * G / h_eff ---

# solar reflectance of bare weathered rail steel
RAIL_REFLECTANCE = 0.25
# effective heat-loss coefficient in W/(m²·K), fitted on published field data
RAIL_H_EFF_W_M2K = 40.0
# reflectance for the optional white-coating scenario (not a measured value)
COATED_RAIL_REFLECTANCE = 0.70
# clear-sky midday radiation used to state the model's rise above air ("full sun")
FULL_SUN_WM2 = 850.0
# rail model variants rerun in every replay, as (reflectance, h_eff in W/(m²·K)): a
# cooler and a hotter end that give about +13 and +19°C in full sun (the estimate's
# uncertainty range), and the white-coating scenario
RAIL_MODEL_CASES = {
    "cooler end": (0.30, 45.0),
    "central": (RAIL_REFLECTANCE, RAIL_H_EFF_W_M2K),
    "hotter end": (0.20, 35.0),
    "coating scenario": (COATED_RAIL_REFLECTANCE, RAIL_H_EFF_W_M2K),
}

# --- alert rules ---

LEVEL_HAZARDOUS = 2
LEVEL_SEVERE = 3

# LHMT official criteria: daily max air temperature
HEAT_DAY_MIN_C = 30.0
# LHMT official criteria: this many hot days in a row is "kaitra"
HEATWAVE_MIN_DAYS = 3

# team assumption, NOT verified: estimated rail temperature with speed-restriction risk
RAIL_RESTRICTION_C = 50.0

# LHMT official criteria: max wind gust in m/s
GUST_HAZARDOUS_MS = 15.0
# LHMT official criteria since Nov 2024: severe gust differs inland and on the coast
GUST_SEVERE_MS = {"inland": 24.0, "coastal": 28.0}

# LHMT official criteria: rain sum over a rolling window
RAIN_WINDOW_H = 12
RAIN_HAZARDOUS_MM = 15.0
RAIN_SEVERE_MM = 50.0

# --- demo mode (SIMULATED heatwave) ---

# fixed forecast run of demo mode, a summer morning (same as the dashboard's demo data),
# so demo outputs look plausible and are the same on every run
DEMO_FORECAST_RUN = "2026-07-20T06:00:00+03:00"
# daily max air temperature of the synthetic heatwave, one value per day
DEMO_DAILY_MAX_AIR_C = [28.0, 31.0, 36.0, 33.0, 32.0, 27.0, 25.0]
DEMO_NIGHT_MIN_AIR_C = 18.0
# coastal points are cooler by this much in the synthetic heatwave
DEMO_COASTAL_COOLING_C = 2.0
DEMO_PEAK_RADIATION_WM2 = 850.0
DEMO_WIND_MS = 3.0
DEMO_GUST_MS = 6.0
DEMO_SUNRISE_H = 5
DEMO_SUNSET_H = 21

# empty file written next to demo outputs: the dashboard labels the weather SIMULATED
# when it finds this file in its data folder
SIMULATED_WEATHER_MARKER_FILE = "SIMULATED_WEATHER"

# --- charts ---

# forecast point shown in the example charts
EXAMPLE_POINT_NAME = "Radviliškis"
CHART_DPI = 200
