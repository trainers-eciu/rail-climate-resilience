import config
import demo
import pandas as pd
import rail_model
import rules


def test_simulated_heatwave_triggers_heatwave_and_rail_alerts():
    forecast_run = pd.Timestamp(config.DEMO_FORECAST_RUN)
    hourly = demo.simulated_hourly_weather(forecast_run, "inland")
    hourly["rail_temp_c"] = rail_model.estimate_rail_temp_c(
        hourly["air_temp_c"],
        hourly["radiation_wm2"],
        config.RAIL_REFLECTANCE,
        config.RAIL_H_EFF_W_M2K,
    )
    alerts = rules.point_alerts(hourly, forecast_run, "inland")
    assert alerts["lead_time_h"].max() <= config.ALERT_WINDOW_H
    assert "kaitra_3day" in alerts["rule"].tolist()
    assert "rail" in alerts["hazard"].tolist()
    assert len(hourly) == 24 * len(config.DEMO_DAILY_MAX_AIR_C)
