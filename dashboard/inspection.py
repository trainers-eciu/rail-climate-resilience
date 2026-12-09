"""
Inspection-gap tracker: which segments need a check before the next diagnostic run.

The diagnostic train passes about every two weeks. Damage from a storm or heatwave just
after a run can stay unnoticed until the next one, so a segment hit after its last run is
flagged when the next run is more than a few days after the event.
"""

import datetime as dt

import pandas as pd


def runs_covering(runs: pd.DataFrame, km: float, status: str) -> pd.DataFrame:
    covers = (runs["km_start"] <= km) & (runs["km_end"] >= km)
    return runs[covers & (runs["status"] == status)]


def run_log_is_out_of_date(
    runs: pd.DataFrame, as_of: pd.Timestamp, interval_days: int
) -> bool:
    """
    True when the latest run in the log starts more than interval_days before as_of.

    A log that ends long before the forecast cannot show which segments were checked
    after the weather, so the inspection list would be empty for the wrong reason.
    """
    if len(runs) == 0:
        return True
    latest_start = runs["start_time"].max()
    return latest_start < as_of - pd.Timedelta(days=interval_days)


def inspection_status(
    segments: pd.DataFrame,
    runs: pd.DataFrame,
    alerts: pd.DataFrame,
    as_of: pd.Timestamp,
    interval_days: int,
    margin_days: int,
) -> pd.DataFrame:
    """
    Last and next diagnostic run, event end and inspection flag per segment.

    A run covers a segment if its km range contains the segment midpoint. The next run is
    the earliest planned run after as_of, or the last run plus interval_days if none is
    planned. The event end is the last alert day of the segment. A next run that lies
    before as_of (an overdue train) or before the event end cannot find the damage, so
    the segment is flagged as well.
    """
    last_alert_day = alerts.groupby("segment_id")["date"].max()
    rows = []
    for segment in segments.to_dict("records"):
        km_mid = (segment["km_start"] + segment["km_end"]) / 2
        done = runs_covering(runs, km_mid, "done")
        planned = runs_covering(runs, km_mid, "planned")
        planned = planned[planned["start_time"] > as_of]

        last_run = done["end_time"].max() if len(done) else None
        next_run = planned["start_time"].min() if len(planned) else None
        if next_run is None and last_run is not None:
            next_run = last_run + pd.Timedelta(days=interval_days)

        event_end: dt.date | None = last_alert_day.get(segment["segment_id"])
        inspect = False
        if event_end is not None:
            hit_after_run = last_run is None or event_end >= last_run.date()
            next_run_misses_event = (
                next_run is None or next_run < as_of or next_run.date() < event_end
            )
            next_run_late = (
                next_run is not None
                and (next_run.date() - event_end).days > margin_days
            )
            inspect = hit_after_run and (next_run_misses_event or next_run_late)

        rows.append(
            {
                "segment_id": segment["segment_id"],
                "last_run": last_run,
                "next_run": next_run,
                "days_since_last_run": (as_of - last_run).days
                if last_run is not None
                else None,
                "event_end": event_end,
                "inspect": inspect,
            }
        )
    return pd.DataFrame(rows)
