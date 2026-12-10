from places import point_label, range_label

STATIONS = [("Vilnius", 0.0), ("Kaišiadorys", 66.8), ("Radviliškis", 191.5)]


def test_point_label():
    assert point_label(STATIONS, 0.3) == "at Vilnius"
    assert point_label(STATIONS, 80.0) == "13 km past Kaišiadorys towards Radviliškis"
    assert point_label(STATIONS, 200.0) == "8 km past Radviliškis"


def test_range_label_between_two_stations():
    assert (
        range_label(STATIONS, 77.0, 80.0)
        == "10-13 km past Kaišiadorys towards Radviliškis"
    )
    assert (
        range_label(STATIONS, 78.9, 79.2)
        == "12 km past Kaišiadorys towards Radviliškis"
    )


def test_range_label_across_a_station():
    assert (
        range_label(STATIONS, 60.0, 70.0)
        == "from 60 km past Vilnius to 3 km past Kaišiadorys"
    )


def test_range_label_from_station_to_station_has_no_at():
    assert range_label(STATIONS, 0.0, 191.5) == "from Vilnius to Radviliškis"
