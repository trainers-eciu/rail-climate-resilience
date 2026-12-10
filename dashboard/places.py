"""
Readable place names along the line, so users never need the internal segment IDs.

Places are described by the stations around them and the distance past the last station,
e.g. "11-13 km past Kaišiadorys towards Radviliškis". Without station positions the
label falls back to the nearest station.
"""

from dataclasses import dataclass

import pandas as pd

# within this distance of a station, a place is called "at <station>"
AT_STATION_KM = 1.0

Stations = list[tuple[str, float]]


@dataclass
class Stretch:
    place: str
    ref: str
    lat: float
    lon: float


def stations_from_table(hubs: pd.DataFrame | None) -> Stations:
    """Station names and km positions, sorted along the line, empty when unknown"""
    if hubs is None:
        return []
    ordered = hubs.sort_values("km")
    return list(zip(ordered["station"].astype(str), ordered["km"].astype(float)))


def station_before(stations: Stations, km: float) -> int:
    """Index of the last station at or before km"""
    index = 0
    for position, (_, station_km) in enumerate(stations):
        if station_km <= km + AT_STATION_KM:
            index = position
    return index


def distance_label(stations: Stations, km: float) -> str:
    """Short label for one position, e.g. "at Šiauliai" or "13 km past Kaišiadorys" """
    name, station_km = stations[station_before(stations, km)]
    distance_km = km - station_km
    if abs(distance_km) <= AT_STATION_KM:
        return f"at {name}"
    return f"{distance_km:.0f} km past {name}"


def position_name(stations: Stations, km: float) -> str:
    """Position without "at", for use after "from" or "to", e.g. "Vilnius" or "13 km past Kaišiadorys" """
    return distance_label(stations, km).removeprefix("at ")


def point_label(stations: Stations, km: float) -> str:
    """Label for one position with the direction, e.g. "13 km past Kaišiadorys towards Radviliškis" """
    index = station_before(stations, km)
    label = distance_label(stations, km)
    if not label.startswith("at ") and index + 1 < len(stations):
        label += f" towards {stations[index + 1][0]}"
    return label


def range_label(stations: Stations, km_start: float, km_end: float) -> str:
    """Label for a stretch, with a km range when it stays between two stations"""
    first = station_before(stations, km_start)
    last = station_before(stations, km_end)
    if first != last:
        return f"from {position_name(stations, km_start)} to {position_name(stations, km_end)}"
    name, station_km = stations[first]
    start_km = round(km_start - station_km)
    end_km = round(km_end - station_km)
    if end_km <= AT_STATION_KM:
        return f"at {name}"
    distance = f"{end_km}" if start_km == end_km else f"{max(start_km, 0)}-{end_km}"
    label = f"{distance} km past {name}"
    if first + 1 < len(stations):
        label += f" towards {stations[first + 1][0]}"
    return label


def stretch(
    segments: pd.DataFrame, first: int, last: int, stations: Stations
) -> Stretch:
    """
    Place, internal reference and midpoint of segments at positions first..last.

    `segments` must be sorted by km with a default index. The reference (segment IDs) is
    kept only for cross-checks with the input files.
    """
    first_segment = segments.iloc[first]
    last_segment = segments.iloc[last]
    if stations:
        place = range_label(stations, first_segment["km_start"], last_segment["km_end"])
    else:
        place = f"near {first_segment['nearest_station']}"
    ref = str(first_segment["segment_id"])
    if last > first:
        ref = f"{ref} to {last_segment['segment_id']}"
    middle = segments.iloc[(first + last) // 2].geometry.interpolate(
        0.5, normalized=True
    )
    return Stretch(place=place, ref=ref, lat=round(middle.y, 5), lon=round(middle.x, 5))
