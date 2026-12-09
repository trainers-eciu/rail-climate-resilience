import config
import geo


def estimated_segments():
    return geo.estimate_segments(
        config.HUB_STATIONS,
        config.LINE_LENGTH_KM,
        config.SEGMENT_LENGTH_KM,
        config.SEGMENT_ID_PREFIX,
        config.SEGMENT_ID_DIGITS,
    )


def forecast_points():
    return geo.place_forecast_points(
        estimated_segments(),
        config.HUB_STATIONS,
        config.POINT_SPACING_KM,
        config.COASTAL_WEST_OF_LON,
    )


def test_estimated_segments_cover_the_whole_line():
    segments = estimated_segments()
    assert len(segments) == 377
    assert segments["segment_id"].iloc[0] == "VK-000"
    assert segments["segment_id"].iloc[-1] == "VK-376"
    assert segments["km_mid"].iloc[-1] == 376.25


def test_points_include_every_hub_in_order_and_about_every_20_km():
    points = forecast_points()
    assert 15 <= len(points) <= 20
    assert set(config.HUB_STATIONS) <= set(points["name"])
    assert points["km_from_vilnius"].is_monotonic_increasing
    assert points["km_from_vilnius"].diff().max() < 30


def test_only_points_near_the_coast_are_coastal():
    areas = forecast_points().set_index("name")["area"]
    assert areas["Klaipėda"] == "coastal"
    assert areas["Kretinga"] == "coastal"
    assert areas["Plungė"] == "inland"
    assert areas["Vilnius"] == "inland"


def test_every_segment_maps_to_a_point():
    segments = estimated_segments()
    segment_map = geo.map_segments_to_points(segments, forecast_points())
    assert len(segment_map) == len(segments)
    assert segment_map["point_id"].notna().all()


def test_segment_ranges_merge_neighbours():
    all_ids = ["VK-000", "VK-001", "VK-002", "VK-003", "VK-004"]
    text = geo.describe_segment_ranges(["VK-000", "VK-001", "VK-003"], all_ids)
    assert text == "VK-000..VK-001;VK-003..VK-003"
