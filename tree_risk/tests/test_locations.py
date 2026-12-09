import config
import geopandas as gpd
import locations
import pandas as pd
from shapely.geometry import LineString, Point

ROUTE = LineString([(0, 0), (10_000, 0)])


def stations():
    gdf = gpd.GeoDataFrame(
        {"name": ["Alpha", "Beta", "Beta", "Far"]},
        geometry=[Point(100, 50), Point(6000, 20), Point(6000, 200), Point(3000, 5000)],
        crs=config.CALC_CRS,
    )
    return locations.route_stations(gdf, ROUTE)


def settlements():
    return gpd.GeoDataFrame(
        {"name": ["Gamma", "Beta"]},
        geometry=[Point(3000, 800), Point(6100, 300)],
        crs=config.CALC_CRS,
    )


def test_route_stations_dedupes_and_drops_far_ones():
    st = stations()
    assert st["name"].tolist() == ["Alpha", "Beta"]
    assert st["km"].tolist() == [0.1, 6.0]


def test_describe_between_two_stations_near_a_settlement():
    text = locations.describe(3.0, Point(3000, 0), stations(), settlements())
    assert text == "between Alpha and Beta, near Gamma"


def test_describe_skips_settlement_named_like_a_station_and_line_ends():
    assert (
        locations.describe(5.9, Point(5900, 0), stations(), settlements())
        == "between Alpha and Beta"
    )
    assert (
        locations.describe(8.0, Point(8000, 0), stations(), settlements())
        == "near Beta"
    )


def test_add_locations_uses_the_stretch_midpoint():
    t = pd.DataFrame({"km_start": [2.0], "km_end": [4.0]})
    out = locations.add_locations(t, ROUTE, stations(), settlements())
    assert out["location"].iat[0] == "between Alpha and Beta, near Gamma"
