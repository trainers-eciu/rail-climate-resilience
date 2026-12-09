import config
import geopandas as gpd
import numpy as np
import pytest
import zones
from shapely.geometry import LineString, box


def hubs(route_len_m):
    """Two fake hubs at both ends of a straight test route."""
    return gpd.GeoDataFrame(
        {"station": ["West", "East"], "km": [0.0, route_len_m / 1000]},
        geometry=gpd.points_from_xy([0, route_len_m], [0, 0]),
        crs=config.CALC_CRS,
    )


def forest(*boxes):
    return gpd.GeoDataFrame(
        {"forest_tag": ["landuse=forest"] * len(boxes)},
        geometry=[box(*b) for b in boxes],
        crs=config.CALC_CRS,
    )


def test_segment_id_format():
    assert config.segment_id(0) == "VK-000"
    assert config.segment_id(42) == "VK-042"
    assert config.segment_id(376) == "VK-376"


def test_merge_intervals_joins_overlaps_and_touching():
    iv = np.array([[5.0, 7.0], [0.0, 2.0], [1.0, 3.0], [3.0, 4.0]])
    merged = zones.merge_intervals(iv)
    np.testing.assert_allclose(merged, [[0, 4], [5, 7]])


def test_merge_intervals_groups_map_inputs_to_merged():
    iv = np.array([[5.0, 7.0], [0.0, 2.0], [1.0, 3.0]])
    merged, order, group = zones.merge_intervals(iv, return_groups=True)
    assert len(merged) == 2
    # sorted inputs: [0,2], [1,3] -> merged 0; [5,7] -> merged 1
    np.testing.assert_array_equal(order, [1, 2, 0])
    np.testing.assert_array_equal(group, [0, 0, 1])


def test_subtract_and_overlap():
    a = np.array([[0.0, 10.0]])
    b = np.array([[2.0, 3.0], [8.0, 12.0]])
    np.testing.assert_allclose(zones.subtract_intervals(a, b), [[0, 2], [3, 8]])
    assert zones.overlap(a, 5, 20) == 5
    assert zones.overlap(np.empty((0, 2)), 0, 1) == 0


def test_zones_tile_the_route_exactly():
    route = LineString([(0, 0), (2500, 0)])
    # forest 4 m north of the track for x in 500..900, 8 m north for x in 1500..1600
    f = forest((500, 4, 900, 50), (1500, 8, 1600, 50))
    z = zones.zone_intervals(route, f)
    total = sum(zones.overlap(z[k], 0, route.length) for k in (1, 2, 3))
    assert total == pytest.approx(route.length)
    # Zone 1 = within 6 m: the buffered box reaches 6 m beyond x = 500..900.
    # Buffer corners are polygons, not true arcs, so allow a few cm.
    exact = 400 + 2 * np.sqrt(6**2 - 4**2)
    assert zones.overlap(z[1], 0, route.length) == pytest.approx(exact, abs=0.1)
    # Zone 2 only from the second box (8 m away), plus the rims of the first
    exact = 100 + 2 * np.sqrt(10**2 - 8**2)
    assert zones.overlap(z[2], 1400, 1700) == pytest.approx(exact, abs=0.1)


def test_segments_fields_and_last_short_segment():
    route = LineString([(0, 0), (2500, 0)])
    f = zones.prepare_forest(forest((500, 4, 900, 50)), route)
    z = zones.zone_intervals(route, f)
    seg = zones.build_segments(route, hubs(route.length), f, z)
    assert seg["segment_id"].tolist() == ["VK-000", "VK-001", "VK-002"]
    assert seg["length_m"].tolist() == [1000, 1000, 500]
    sums = seg[["zone1_m", "zone2_m", "zone3_m"]].sum(axis=1)
    np.testing.assert_allclose(sums, seg["length_m"], atol=0.05)
    assert seg["worst_zone"].tolist() == [1, 3, 3]
    assert seg["min_forest_dist_m"].iloc[0] == pytest.approx(4)
    assert seg["nearest_station"].tolist() == [
        "West",
        "East",
        "East",
    ]  # midpoints 0.5, 1.5, 2.25 km


def test_min_forest_distance_is_capped():
    route = LineString([(0, 0), (1000, 0)])
    far = forest((0, 2000, 100, 2100))  # 2 km away: outside the search radius
    seg = zones.build_segments(
        route, hubs(route.length), far, zones.zone_intervals(route, far)
    )
    assert seg["min_forest_dist_m"].iloc[0] == config.FOREST_SEARCH_M
    assert seg["worst_zone"].iloc[0] == 3


def test_summary_adds_up():
    route_len = 2500.0
    z = {
        1: np.array([[0.0, 100.0]]),
        2: np.array([[100.0, 300.0]]),
        3: np.array([[300.0, 2500.0]]),
    }
    s = zones.summary_table(route_len, z, {"can reach": np.array([[50.0, 150.0]])})
    assert s["km"].iloc[1:4].sum() == pytest.approx(s["km"].iloc[0])
    assert s["pct"].iloc[1:4].sum() == pytest.approx(100.0)
    assert s["km"].iloc[4] == pytest.approx(0.1)


def test_worst_zone_of_a_stretch():
    z = {
        1: np.array([[0.0, 10.0]]),
        2: np.array([[10.0, 30.0]]),
        3: np.array([[30.0, 100.0]]),
    }
    assert zones.worst_zone(z, 5, 40) == 1
    assert zones.worst_zone(z, 15, 40) == 2
    assert zones.worst_zone(z, 50, 60) == 3
