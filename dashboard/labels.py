"""
Data labels for the header: which data on screen is made up, simulated or a replay.

Every label must stay visible, but the header should not push the map off the screen. So
the header shows one short box with all labels in bold and one sentence, and the longer
explanations go into a folded section below it.
"""

from dataclasses import dataclass


@dataclass
class DataLabel:
    """Short header box: bold labels, one sentence and whether anything is made up"""

    labels: str
    summary: str
    is_made_up: bool


def data_label(
    is_demo: bool,
    is_simulated_weather: bool,
    replay_title: str | None,
    has_simulated_sensors: bool,
) -> DataLabel | None:
    """Header box for the loaded data, None when everything is real and live"""
    labels = []
    if is_demo:
        labels.append("DEMO DATA")
    if is_simulated_weather:
        labels.append("SIMULATED WEATHER")
    if replay_title:
        labels.append(f"REPLAY: {replay_title}")
    if has_simulated_sensors:
        labels.append("SIMULATED SENSORS")
    if not labels:
        return None

    if is_demo:
        summary = "Everything on this screen is made up for testing."
    elif is_simulated_weather and has_simulated_sensors:
        summary = "Made-up weather and sensor readings, not a real forecast."
    elif is_simulated_weather:
        summary = "Made-up weather, not a real forecast."
    elif replay_title and has_simulated_sensors:
        summary = "Real archived forecast, made-up sensor readings."
    elif replay_title:
        summary = "Real archived forecast, not today's weather."
    else:
        summary = "Made-up sensor readings, no real sensors are connected."
    made_up = is_demo or is_simulated_weather or has_simulated_sensors
    return DataLabel(". ".join(labels), summary, made_up)


def data_details(
    is_demo: bool,
    is_simulated_weather: bool,
    replay_text: str | None,
    has_simulated_sensors: bool,
) -> list[str]:
    """Longer explanation of each label, for the folded section under the header box"""
    details = []
    if is_demo:
        details.append(
            "**Demo data:** every input file is made up for testing, not a real "
            "forecast or measurement."
        )
    if is_simulated_weather:
        details.append(
            "**Simulated weather:** the forecast, alerts and charts come from simulated "
            "weather, not a real forecast."
        )
    if replay_text:
        details.append(
            f"**Replay:** {replay_text}. The tree risk and the weather forecast are real "
            "data: open data and an archived forecast, not today's weather."
        )
    if has_simulated_sensors:
        details.append(
            "**Simulated sensors:** the sensors on the map and their readings are made "
            "up from the forecast, no real sensors are connected."
        )
    if is_simulated_weather or replay_text:
        details.append(
            "**One forecast:** a live system updates the forecast several times a day. "
            "This scenario keeps the one forecast made before the event, to show how "
            "early it warned."
        )
    return details
