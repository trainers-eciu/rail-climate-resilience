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


def full_sun_rise(case: str) -> float:
    reflectance, h_eff_w_m2k = config.RAIL_MODEL_CASES[case]
    return rail_model.estimate_rail_temp_c(
        0.0, config.FULL_SUN_WM2, reflectance, h_eff_w_m2k
    )


def test_uncertainty_range_is_about_plus_minus_3_degrees_in_full_sun():
    central = full_sun_rise("central")
    assert full_sun_rise("cooler end") == pytest.approx(central - 3, abs=0.5)
    assert full_sun_rise("hotter end") == pytest.approx(central + 3, abs=0.5)


def test_hotter_end_stays_within_the_published_20_degrees_above_air():
    assert full_sun_rise("hotter end") <= 20.0


def test_coating_cools_by_5_to_10_degrees_in_full_sun_as_published():
    cooling = full_sun_rise("central") - full_sun_rise("coating scenario")
    assert 5.0 <= cooling <= 10.0
