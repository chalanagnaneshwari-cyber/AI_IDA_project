"""Tests for sensor thresholds and formatting helpers."""

import math

from modules.config import format_value, sensor_status


def test_temperature_thresholds():
    assert sensor_status("engine_temperature_c", 92) == "HEALTHY"
    assert sensor_status("engine_temperature_c", 105) == "WARNING"
    assert sensor_status("engine_temperature_c", 118) == "CRITICAL"


def test_low_direction_thresholds():
    assert sensor_status("battery_voltage_v", 13.6) == "HEALTHY"
    assert sensor_status("battery_voltage_v", 11.9) == "WARNING"
    assert sensor_status("battery_voltage_v", 11.4) == "CRITICAL"
    assert sensor_status("battery_voltage_v", 15.0) == "WARNING"


def test_unknown_values():
    assert sensor_status("oil_pressure", None) == "UNKNOWN"
    assert sensor_status("oil_pressure", "not-a-number") == "UNKNOWN"
    assert sensor_status("oil_pressure", math.nan) == "UNKNOWN"
    assert sensor_status("does_not_exist", 10) == "UNKNOWN"


def test_format_value():
    assert format_value("engine_rpm", 1750) == "1750 rpm"
    assert format_value("battery_voltage_v", 13.456) == "13.46 V"
    assert format_value("engine_temperature_c", None) == "--"
