"""Forecast points along the line and the segment-to-point mapping (pure logic, no I/O)"""

import math

import numpy as np
import pandas as pd

EARTH_RADIUS_KM = 6371.0


def distance_km(lat_a, lon_a, lat_b, lon_b):
    """Great-circle distance in km, works on numbers and broadcasting numpy arrays"""
    lat_a, lon_a, lat_b, lon_b = (
        np.radians(value) for value in (lat_a, lon_a, lat_b, lon_b)
    )
    half_chord = (
        np.sin((lat_b - lat_a) / 2) ** 2
        + np.cos(lat_a) * np.cos(lat_b) * np.sin((lon_b - lon_a) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(half_chord))


def make_segment_id(index: int, prefix: str, digits: int) -> str:
    """Segment ID for the segment that starts at km `index`, e.g. 42 -> VK-042"""
    return f"{prefix}{index:0{digits}d}"


def estimate_segments(
    hub_stations: dict[str, tuple[float, float]],
    line_length_km: float,
    segment_length_km: float,
    id_prefix: str,
    id_digits: int,
) -> pd.DataFrame:
    """
    Estimate segment centres when the real segment file is not available yet.

    The line is drawn as straight legs between the hub stations. Straight legs are shorter
    than the real track, so all distances are scaled up to the known line length. The
    result has the same columns as the real file: segment_id, km_mid, lat, lon.
    """
    hub_lats = np.array([lat for lat, _ in hub_stations.values()])
    hub_lons = np.array([lon for _, lon in hub_stations.values()])
    leg_km = distance_km(hub_lats[:-1], hub_lons[:-1], hub_lats[1:], hub_lons[1:])
    straight_km = np.concatenate([[0.0], np.cumsum(leg_km)])
    hub_km = straight_km * line_length_km / straight_km[-1]

    segment_count = math.ceil(line_length_km / segment_length_km)
    starts_km = np.arange(segment_count) * segment_length_km
    ends_km = np.minimum(starts_km + segment_length_km, line_length_km)
    mids_km = (starts_km + ends_km) / 2
    return pd.DataFrame(
        {
            "segment_id": [
                make_segment_id(i, id_prefix, id_digits) for i in range(segment_count)
            ],
            "km_mid": mids_km,
            "lat": np.interp(mids_km, hub_km, hub_lats),
            "lon": np.interp(mids_km, hub_km, hub_lons),
        }
    )


def nearest_segment_index(segments: pd.DataFrame, lat: float, lon: float) -> int:
    """Row position of the segment whose centre is closest to (lat, lon)"""
    distances = distance_km(
        segments["lat"].to_numpy(), segments["lon"].to_numpy(), lat, lon
    )
    return int(np.argmin(distances))


def place_forecast_points(
    segments: pd.DataFrame,
    hub_stations: dict[str, tuple[float, float]],
    spacing_km: float,
    coastal_west_of_lon: float,
) -> pd.DataFrame:
    """
    Place forecast points at every hub station and roughly every `spacing_km` between them.

    Hubs keep their station coordinates. Points between hubs sit on the centre of the
    segment at that distance along the line. A point is coastal when it lies west of
    `coastal_west_of_lon`, otherwise inland.
    """
    segment_kms = segments["km_mid"].to_numpy()
    hub_names = list(hub_stations)
    hub_kms = []
    for name in hub_names:
        lat, lon = hub_stations[name]
        hub_kms.append(float(segment_kms[nearest_segment_index(segments, lat, lon)]))

    rows = []
    for hub_index, name in enumerate(hub_names):
        lat, lon = hub_stations[name]
        rows.append(
            {
                "name": name,
                "lat": lat,
                "lon": lon,
                "km_from_vilnius": hub_kms[hub_index],
            }
        )
        if hub_index == len(hub_names) - 1:
            break
        next_name = hub_names[hub_index + 1]
        gap_km = hub_kms[hub_index + 1] - hub_kms[hub_index]
        part_count = max(1, round(gap_km / spacing_km))
        for part in range(1, part_count):
            target_km = hub_kms[hub_index] + gap_km * part / part_count
            segment = segments.iloc[int(np.argmin(np.abs(segment_kms - target_km)))]
            rows.append(
                {
                    "name": f"{name}-{next_name} {part}",
                    "lat": float(segment["lat"]),
                    "lon": float(segment["lon"]),
                    "km_from_vilnius": float(segment["km_mid"]),
                }
            )

    points = pd.DataFrame(rows)
    points.insert(
        0, "point_id", [f"WP-{number:02d}" for number in range(1, len(points) + 1)]
    )
    points["km_from_vilnius"] = points["km_from_vilnius"].round(1)
    points["lat"] = points["lat"].round(4)
    points["lon"] = points["lon"].round(4)
    points["area"] = np.where(points["lon"] < coastal_west_of_lon, "coastal", "inland")
    return points


def map_segments_to_points(
    segments: pd.DataFrame, points: pd.DataFrame
) -> pd.DataFrame:
    """Give every segment the point_id of the forecast point nearest to its centre"""
    distances = distance_km(
        segments["lat"].to_numpy()[:, None],
        segments["lon"].to_numpy()[:, None],
        points["lat"].to_numpy()[None, :],
        points["lon"].to_numpy()[None, :],
    )
    nearest = np.argmin(distances, axis=1)
    return pd.DataFrame(
        {
            "segment_id": segments["segment_id"].to_numpy(),
            "point_id": points["point_id"].to_numpy()[nearest],
        }
    )


def describe_segment_ranges(segment_ids: list[str], all_segment_ids: list[str]) -> str:
    """
    Compact text for a set of segments, e.g. "VK-000..VK-012;VK-015..VK-015".

    Ranges follow the order of `all_segment_ids`, so neighbours along the line merge.
    """
    wanted = set(segment_ids)
    ranges = []
    range_start = None
    previous = None
    for segment_id in all_segment_ids:
        if segment_id in wanted:
            if range_start is None:
                range_start = segment_id
            previous = segment_id
        elif range_start is not None:
            ranges.append(f"{range_start}..{previous}")
            range_start = None
    if range_start is not None:
        ranges.append(f"{range_start}..{previous}")
    return ";".join(ranges)
