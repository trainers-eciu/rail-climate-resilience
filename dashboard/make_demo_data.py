"""
Fill dashboard/data with the demo inputs.

The tree files are the real output of the tree-fall layer and the weather files are a real
replay of a past storm forecast, both copied unchanged. Only the diagnostic run log is made
up, because no open source has one. Marker files tell the app what it shows: REPLAY for the
replayed weather and DEMO_RUN_LOG for the made-up log.
"""

import shutil

import geopandas as gpd
import pandas as pd

import config

TREE_FILES = [
    "segments.geojson",
    "hotspots.csv",
    "sensitivity.csv",
    "assets.geojson",
    "hubs.geojson",
]
WEATHER_FILES = ["alerts.csv", "forecast.csv", "weather_points.csv"]
# markers of other data kinds, removed so they cannot mislabel these files
OTHER_MARKER_FILES = [config.DEMO_MARKER_FILE, config.SIMULATED_WEATHER_MARKER_FILE]
# made-up diagnostic train log around the storm: (run_id, status, start, end), full line
DIAGNOSTIC_RUNS = [
    ("DR-2024-13", "done", "2024-06-26T08:00", "2024-06-26T16:30"),
    ("DR-2024-14", "done", "2024-07-10T08:00", "2024-07-10T16:40"),
    ("DR-2024-15", "done", "2024-07-24T08:00", "2024-07-24T16:20"),
    ("DR-2024-16", "planned", "2024-08-07T08:00", "2024-08-07T16:30"),
]


def make_diagnostic_runs(route_km: float) -> pd.DataFrame:
    rows = []
    for run_id, status, start, end in DIAGNOSTIC_RUNS:
        rows.append(
            {
                "run_id": run_id,
                "status": status,
                "start_time": pd.Timestamp(start, tz=config.TIMEZONE),
                "end_time": pd.Timestamp(end, tz=config.TIMEZONE),
                "km_start": 0.0,
                "km_end": round(route_km, 3),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    out = config.DATA_DIR
    out.mkdir(exist_ok=True)
    for marker in OTHER_MARKER_FILES:
        (out / marker).unlink(missing_ok=True)

    for name in TREE_FILES:
        shutil.copyfile(config.DEMO_TREE_SOURCE_DIR / name, out / name)
    for name in WEATHER_FILES:
        shutil.copyfile(config.DEMO_WEATHER_SOURCE_DIR / name, out / name)

    route_km = float(gpd.read_file(out / "segments.geojson")["km_end"].max())
    make_diagnostic_runs(route_km).to_csv(out / "diagnostic_runs.csv", index=False)

    (out / config.REPLAY_MARKER_FILE).write_text(config.DEMO_REPLAY_TEXT + "\n")
    (out / config.DEMO_RUN_LOG_MARKER_FILE).write_text(
        "The diagnostic run log in this folder is made up. Delete this file when using a "
        "real run log.\n"
    )
    print(f"Demo data written to {out}")


if __name__ == "__main__":
    main()
