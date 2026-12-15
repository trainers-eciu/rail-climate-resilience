from labels import data_details, data_label


def test_no_label_for_real_live_data():
    assert data_label(False, False, None, False) is None
    assert data_details(False, False, None, False) == []


def test_simulated_weather_and_sensors_share_one_box():
    label = data_label(False, True, None, True)
    assert label is not None
    assert label.labels == "SIMULATED WEATHER. SIMULATED SENSORS"
    assert label.summary == "Made-up weather and sensor readings, not a real forecast."
    assert label.is_made_up


def test_replay_with_simulated_sensors():
    label = data_label(False, False, "28-29 July 2024 storm", True)
    assert label is not None
    assert label.labels == "REPLAY: 28-29 July 2024 storm. SIMULATED SENSORS"
    assert label.summary == "Real archived forecast, made-up sensor readings."
    assert label.is_made_up


def test_replay_alone_is_real_data():
    label = data_label(False, False, "28-29 July 2024 storm", False)
    assert label is not None
    assert label.summary == "Real archived forecast, not today's weather."
    assert not label.is_made_up


def test_demo_data_comes_first_and_says_everything_is_made_up():
    label = data_label(True, True, None, False)
    assert label is not None
    assert label.labels == "DEMO DATA. SIMULATED WEATHER"
    assert label.summary == "Everything on this screen is made up for testing."


def test_only_simulated_sensors():
    label = data_label(False, False, None, True)
    assert label is not None
    assert label.labels == "SIMULATED SENSORS"
    assert label.is_made_up


def test_details_keep_the_full_replay_text():
    details = data_details(
        False, False, "Replay of the storm, as forecast on 27 July", True
    )
    assert len(details) == 3
    assert "Replay of the storm, as forecast on 27 July" in details[0]
    assert details[1].startswith("**Simulated sensors:**")
    assert details[2].startswith("**One forecast:**")
