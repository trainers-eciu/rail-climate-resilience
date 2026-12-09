import canopy
import config
import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import LineString

Z = config.CONTACT_WIRE_HEIGHT_M
L = 10_000.0


def cells(*trees):
    """(position along the route m, height h, distance d) per tree."""
    m, h, d = (np.array(v, dtype=float) for v in zip(*trees, strict=True))
    return m, h, d


def test_track_reach_is_a_chord_around_the_tree():
    m, h, d = cells((5000, 10, 6))
    reach, tallest, closest = canopy.reach_stretches(m, h, d, L, layer="track")
    half = np.sqrt(10**2 - 6**2)  # 8 m
    np.testing.assert_allclose(reach, [[5000 - half, 5000 + half]])
    assert tallest[0] == 10
    assert closest[0] == 6


def test_wire_needs_height_over_the_slant_distance():
    # 4 m tree 4 m away reaches the track but not a wire 5.5 m up (needs ~6.8 m)
    m, h, d = cells((1000, 4, 4))
    assert len(canopy.reach_stretches(m, h, d, L, layer="track")[0]) == 1
    assert len(canopy.reach_stretches(m, h, d, L, layer="wire")[0]) == 0

    m, h, d = cells((1000, 10, 6))
    reach, _, _ = canopy.reach_stretches(m, h, d, L, layer="wire")
    half = np.sqrt(10**2 - 6**2 - Z**2)
    np.testing.assert_allclose(reach, [[1000 - half, 1000 + half]])


def test_cutoffs_drop_trees_and_overlaps_merge():
    m, h, d = cells((1000, 12, 3.5), (1005, 12, 3.5), (3000, 4, 3.5))
    reach, tallest, _ = canopy.reach_stretches(m, h, d, L, layer="track")
    assert len(reach) == 2  # first two trees overlap into one stretch
    assert tallest.tolist() == [12, 4]
    reach, _, _ = canopy.reach_stretches(m, h, d, L, layer="track", min_dist=4.0)
    assert len(reach) == 0
    reach, _, _ = canopy.reach_stretches(m, h, d, L, layer="track", min_height=5.0)
    assert len(reach) == 1


def test_sensitivity_grid_and_wire_never_exceeds_track():
    route = LineString([(0, 0), (L, 0)])
    km = np.arange(0, 10)
    segments = gpd.GeoDataFrame(
        {
            "segment_id": [config.segment_id(int(i)) for i in km],
            "km_start": km,
            "km_end": km + 1,
        },
        geometry=[LineString([(i * 1000, 0), (i * 1000 + 1000, 0)]) for i in km],
        crs=config.CALC_CRS,
    )
    m, h, d = cells((1500, 20, 3.2), (4500, 9, 4.5), (7500, 6, 5.5))
    sens = canopy.sensitivity(segments, m, h, d, route.length)
    n = len(config.SENSITIVITY_MIN_DIST_M) * len(config.SENSITIVITY_MIN_HEIGHT_M) * 2
    assert len(sens) == n
    pivot = sens.pivot_table(
        index=["min_dist_m", "min_height_m"], columns="layer", values="reach_km"
    )
    assert (pivot["wire"] <= pivot["track"]).all()
    loosest = sens[
        (sens.min_dist_m == 3) & (sens.min_height_m == 3) & (sens.layer == "track")
    ]
    assert loosest["n_segments"].iat[0] == 3
    assert loosest["top5_segment_ids"].iat[0].split(";")[0] == "VK-001"  # the 20 m tree
    assert canopy.headline_range(sens, "track").endswith("%)")


def test_headline_range_format():
    import pandas as pd

    sens = pd.DataFrame(
        {"layer": ["wire", "wire"], "reach_km": [7.94, 12.3], "reach_pct": [2.11, 3.27]}
    )
    assert canopy.headline_range(sens, "wire") == "7.94–12.30 km (2.11–3.27 %)"
    assert pytest.approx(12.3) == sens["reach_km"].max()
