"""
Combined priority: weather alerts weighed by tree risk on the segment.

A storm only matters where trees can reach the wires, so a wind alert there is the top
priority. Reach to the wires is used rather than forest zones, because much of the tree
risk is in tree belts that are not mapped as forest.
"""

from enum import IntEnum

import pandas as pd

import config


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
            "Severe wind anywhere, or hazardous wind near forest (Zone 1 or 2) or "
            "where trees can reach the track, or any severe heat, rail or rain alert"
        ),
    ),
    ("Watch", "Any other alert"),
    ("Normal", "No alert"),
]

HAZARD_LABELS = {
    "wind": "Wind gusts",
    "heat": "Heat",
    "rail": "Rail temperature",
    "rain": "Heavy rain",
}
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


def suggested_action(hazard: str, priority: Priority) -> str:
    if hazard == "wind" and priority == Priority.ACT_NOW:
        return "Send a crew to check the trees by the line, keep a repair team ready"
    if hazard == "wind":
        return "Keep a repair team on standby"
    if hazard == "rail":
        return "Consider a speed restriction (50°C rule is a team assumption)"
    if hazard == "heat":
        return "Check trackside cabinets and rails on sunny stretches"
    if hazard == "rain":
        return "Check culverts and drainage"
    return "Watch the forecast"


def add_alert_priority(alerts: pd.DataFrame, segments: pd.DataFrame) -> pd.DataFrame:
    """Alerts with the segment's tree risk and a priority per alert row"""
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


def stretch_labels(segments: pd.DataFrame, first: int, last: int) -> tuple[str, str]:
    """Place name and segment range for segments at positions first..last (km order)"""
    first_segment = segments.iloc[first]
    last_segment = segments.iloc[last]
    first_station = first_segment["nearest_station"]
    last_station = last_segment["nearest_station"]
    place = f"near {first_station}"
    if first_station != last_station:
        place = f"{first_station} to {last_station}"
    segment_range = first_segment["segment_id"]
    if last > first:
        segment_range = f"{first_segment['segment_id']}–{last_segment['segment_id']}"
    return place, segment_range


def alert_table(
    prioritised_alerts: pd.DataFrame, segments: pd.DataFrame
) -> pd.DataFrame:
    """
    One row per stretch of neighbouring segments with the same hazard, level and priority.

    Each segment first gets one row per hazard (highest level, most urgent priority,
    first and last alert day, shortest lead time). Rows are sorted by priority, then
    lead time. `segments` must be sorted by km.
    """
    positions = {
        segment_id: index for index, segment_id in enumerate(segments["segment_id"])
    }
    per_segment = (
        prioritised_alerts.groupby(["segment_id", "hazard"])
        .agg(
            level=("level", "max"),
            priority=("priority", "min"),
            first_day=("date", "min"),
            last_day=("date", "max"),
            lead_time_h=("lead_time_h", "min"),
        )
        .reset_index()
    )
    per_segment["position"] = per_segment["segment_id"].map(positions)

    rows = []
    for _, group in per_segment.groupby(["hazard", "level", "priority"]):
        hazard = str(group["hazard"].iloc[0])
        level = int(group["level"].iloc[0])
        priority = Priority(int(group["priority"].iloc[0]))
        for first, last in consecutive_runs(sorted(group["position"])):
            stretch = group[(group["position"] >= first) & (group["position"] <= last)]
            place, segment_range = stretch_labels(segments, first, last)
            rows.append(
                {
                    "Priority": PRIORITY_LABELS[priority],
                    "Place": place,
                    "Segments": segment_range,
                    "Hazard": HAZARD_LABELS.get(hazard, hazard),
                    "Level": LEVEL_LABELS.get(level, str(level)),
                    "From": stretch["first_day"].min(),
                    "To": stretch["last_day"].max(),
                    "Lead time (h)": round(stretch["lead_time_h"].min()),
                    "Suggested action": suggested_action(hazard, priority),
                    "sort_priority": priority.value,
                }
            )
    if not rows:
        return pd.DataFrame()
    table = pd.DataFrame(rows).sort_values(["sort_priority", "Lead time (h)"])
    return table.drop(columns="sort_priority").reset_index(drop=True)
