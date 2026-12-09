import config
import pytest
import rail_model


def estimate(air_temp_c, radiation_wm2):
    return rail_model.estimate_rail_temp_c(
        air_temp_c, radiation_wm2, config.RAIL_REFLECTANCE, config.RAIL_H_EFF_W_M2K
    )


def test_full_sun_puts_rail_about_16_degrees_above_air():
    assert estimate(25.0, 850.0) - 25.0 == pytest.approx(15.94, abs=0.01)


def test_no_sun_gives_air_temperature():
    assert estimate(12.0, 0.0) == 12.0


def test_rail_reaches_50_only_near_34_degrees_air_in_full_sun():
    assert estimate(34.0, 850.0) == pytest.approx(49.9, abs=0.1)


def test_coating_scenario_runs_cooler():
    coated = rail_model.estimate_rail_temp_c(
        30.0, 850.0, config.COATED_RAIL_REFLECTANCE, config.RAIL_H_EFF_W_M2K
    )
    assert coated < estimate(30.0, 850.0)
