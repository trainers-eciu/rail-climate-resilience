"""Rail temperature estimate shared by the whole team (pure logic, no I/O)"""


def estimate_rail_temp_c(
    air_temp_c, radiation_wm2, reflectance: float, h_eff_w_m2k: float
):
    """
    Estimate rail temperature from air temperature and solar radiation.

    T_rail = T_air + (1 - R) * G / h_eff. The rail absorbs the share (1 - R) of the
    sunlight G and loses heat to the air at h_eff per kelvin of difference. With R = 0.25
    and h_eff = 40 W/(m²·K), full sun (850 W/m²) puts bare rail about 16°C above air.
    Works on numbers, numpy arrays and pandas Series. The result is an estimate, not a
    measurement.
    """
    return air_temp_c + (1.0 - reflectance) * radiation_wm2 / h_eff_w_m2k
