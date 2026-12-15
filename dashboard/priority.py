"""
Combined priority: weather alerts weighed by tree risk on the segment.

A storm only matters where trees can reach the wires, so a wind alert there is the top
priority. Reach to the wires is used rather than forest zones, because much of the tree
risk is in tree belts that are not mapped as forest.
"""

from enum import IntEnum

import pandas as pd

import config
from places import Stations, stretch


class Priority(IntEnum):
    ACT_NOW = 0
    PREPARE = 1
    WATCH = 2
    NORMAL = 3


PRIORITY_LABELS = {
    Priority.ACT_NOW: "Act now",
    Priority.PREPARE: "Prepare",
    Priority.WATCH: "Watch",
    Priority.NORMAL: "Normal",
}

PRIORITY_RULE = [
    ("Act now", "Wind alert (any level) where trees can reach the wires"),
    (
        "Prepare",
        (
            "Severe wind anywhere, or hazardous wind where forest is within 10 m of the track or "
            "where trees can reach the track, or any severe heat, rail, rain or "
            "culvert water alert"
        ),
    ),
    ("Watch", "Any other alert"),
    ("Normal", "No alert, or only a rail alert that the rail sensor did not confirm"),
]

HAZARD_LABELS = {
    "wind": "Wind gusts",
    "heat": "Heat",
    "rail": "Rail temperature",
    "rain": "Heavy rain",
    "water": "Culvert water level",
}
SOURCE_LABELS = {"forecast": "Forecast", "sensor": "Sensor (simulated)"}
LEVEL_LABELS = {config.HAZARDOUS_LEVEL: "Hazardous", config.SEVERE_LEVEL: "Severe"}


def alert_priority(
    hazard: str,
    level: int,
    can_reach_wire: bool,
    can_reach_track: bool,
    worst_zone: int,
) -> Priority:
    if hazard == "wind":
        if can_reach_wire:
            return Priority.ACT_NOW
        near_forest = worst_zone in (1, 2)
        if level >= config.SEVERE_LEVEL or near_forest or can_reach_track:
            return Priority.PREPARE
        return Priority.WATCH
    if level >= config.SEVERE_LEVEL:
        return Priority.PREPARE
    return Priority.WATCH


def suggested_action(hazard: str, priority: Priority, confirmation: str = "") -> str:
    if hazard == "wind" and priority == Priority.ACT_NOW:
        return "Send a crew to check the trees by the line, keep a repair team ready"
    if hazard == "wind":
        return "Keep a repair team on standby"
    if hazard == "rail" and confirmation == config.NOT_CONFIRMED:
        return (
            "No speed restriction for now, the rail sensor stays under "
            f"{config.RAIL_SPEED_LIMIT_C:.0f}°C"
        )
    if hazard == "rail":
        return (
            "Consider a speed restriction "
            f"({config.RAIL_SPEED_LIMIT_C:.0f}°C rule is a team assumption)"
        )
    if hazard == "heat":
        return "Check trackside cabinets and rails on sunny stretches"
    if hazard == "rain":
        return "Check culverts and drainage"
    if hazard == "water":
        return "Check the culvert and the embankment for washout"
    return "Watch the forecast"


def add_alert_priority(alerts: pd.DataFrame, segments: pd.DataFrame) -> pd.DataFrame:
    """
    Alerts with the segment's tree risk and a priority per alert row.

    A rail alert that the rail sensor on its segment did not confirm gets Normal, so it
    stays visible in the table but no longer colours the map.
    """
    tree_columns = ["segment_id", "tree_can_reach_wire", "tree_can_reach", "worst_zone"]
    merged = alerts.merge(segments[tree_columns], on="segment_id", how="left")
    merged["priority"] = [
        alert_priority(
            row["hazard"],
            int(row["level"]),
            bool(row["tree_can_reach_wire"]),
            bool(row["tree_can_reach"]),
            int(row["worst_zone"]),
        )
        for row in merged.to_dict("records")
    ]
    if "confirmation" in merged.columns:
        rail_not_confirmed = (merged["hazard"] == "rail") & (
            merged["confirmation"] == config.NOT_CONFIRMED
        )
        merged.loc[rail_not_confirmed, "priority"] = Priority.NORMAL
    return merged


def segment_priority(
    segment_ids: pd.Series, prioritised_alerts: pd.DataFrame
) -> pd.Series:
    """Label of the most urgent alert per segment, "Normal" for segments without alerts"""
    most_urgent = prioritised_alerts.groupby("segment_id")["priority"].min()
    priorities = segment_ids.map(most_urgent).fillna(Priority.NORMAL).astype(int)
    return priorities.map(PRIORITY_LABELS)


def consecutive_runs(positions: list[int]) -> list[tuple[int, int]]:
    """Group sorted positions into (first, last) runs of neighbours, e.g. 1 2 3 7 -> (1, 3), (7, 7)"""
    runs = []
    for position in positions:
        if runs and position == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], position)
        else:
            runs.append((position, position))
    return runs


def combined_confirmation(labels: pd.Series) -> str:
    """
    One sensor check for several alert days: confirmed if any day was confirmed, else
    not confirmed if any measured day stayed below, else not yet measured
    """
    for label in (config.CONFIRMED, config.NOT_CONFIRMED, config.NOT_YET_MEASURED):
        if (labels == label).any():
            return label
    return ""


def alert_table(
    prioritised_alerts: pd.DataFrame, segments: pd.DataFrame, stations: Stations
) -> pd.DataFrame:
    """
    One row per stretch of neighbouring segments with the same hazard, level and priority.

    Each segment first gets one row per hazard and source (highest level, most urgent
    priority, first and last alert day, earliest start, combined sensor check). Stretches
    also split where the source or the sensor check changes. Rows are sorted by
    priority, then sensor-checked and sensor-raised rows first, then start.
    `first_position` and `last_position` locate the stretch in `segments`, for the map.
    `segments` must be sorted by km with a default index.
    """
    positions = {
        segment_id: index for index, segment_id in enumerate(segments["segment_id"])
    }
    alerts = prioritised_alerts.copy()
    if "source" not in alerts.columns:
        alerts["source"] = "forecast"
    if "confirmation" not in alerts.columns:
        alerts["confirmation"] = ""
    alerts["start"] = alerts["forecast_run"] + pd.to_timedelta(
        alerts["lead_time_h"], unit="h"
    )
    per_segment = (
        alerts.groupby(["segment_id", "hazard", "source"])
        .agg(
            level=("level", "max"),
            priority=("priority", "min"),
            first_day=("date", "min"),
            last_day=("date", "max"),
            start=("start", "min"),
            lead_time_h=("lead_time_h", "min"),
            confirmation=("confirmation", combined_confirmation),
        )
        .reset_index()
    )
    per_segment["position"] = per_segment["segment_id"].map(positions)

    rows = []
    group_keys = ["hazard", "level", "priority", "source", "confirmation"]
    for _, group in per_segment.groupby(group_keys):
        hazard = str(group["hazard"].iloc[0])
        source = str(group["source"].iloc[0])
        confirmation = str(group["confirmation"].iloc[0])
        level = int(group["level"].iloc[0])
        priority = Priority(int(group["priority"].iloc[0]))
        for first, last in consecutive_runs(sorted(group["position"])):
            part = group[(group["position"] >= first) & (group["position"] <= last)]
            where = stretch(segments, first, last, stations)
            rows.append(
                {
                    "Priority": PRIORITY_LABELS[priority],
                    "Place": where.place,
                    "Hazard": HAZARD_LABELS.get(hazard, hazard),
                    "Level": LEVEL_LABELS.get(level, str(level)),
                    "Starts": part["start"].min(),
                    "Lead time (h)": round(part["lead_time_h"].min()),
                    "Until": part["last_day"].max(),
                    "Suggested action": suggested_action(
                        hazard, priority, confirmation
                    ),
                    "Source": SOURCE_LABELS.get(source, source),
                    "Sensor check": confirmation,
                    "Length (km)": last - first + 1,
                    "Lat": where.lat,
                    "Lon": where.lon,
                    "Ref": where.ref,
                    "first_position": first,
                    "last_position": last,
                    "sort_priority": priority.value,
                    "sort_no_sensor": confirmation == "" and source == "forecast",
                }
            )
    if not rows:
        return pd.DataFrame()
    table = pd.DataFrame(rows).sort_values(
        ["sort_priority", "sort_no_sensor", "Starts"]
    )
    return table.drop(columns=["sort_priority", "sort_no_sensor"]).reset_index(
        drop=True
    )
