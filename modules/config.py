"""Central paths, sensor specifications and diagnostic thresholds.

All thresholds used by the rule engine, alerts and the simulator live here so
that the dashboard, the rules and the alerts always agree with each other.
"""

from __future__ import annotations

import math
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
MODELS_DIR = os.path.join(BASE_DIR, "models")
PAGES_DIR = os.path.join(BASE_DIR, "pages")
IMAGES_DIR = os.path.join(BASE_DIR, "images")

DATASET_PATH = os.path.join(DATA_DIR, "explainable_car_breakdown_dataset.csv")
RAW_DATASET_PATH = os.path.join(DATA_DIR, "explainable_car_breakdown_raw_uncleaned.csv")
LIVE_HISTORY_CSV = os.path.join(DATA_DIR, "live_car_history.csv")
DB_PATH = os.path.join(DATA_DIR, "diagnostics.db")

# Existing binary risk model produced by src/train_model.py
BINARY_MODEL_PATH = os.path.join(BASE_DIR, "app", "car_breakdown_model.pkl")
# New multi-class fault model trained from the same dataset
FAULT_MODEL_PATH = os.path.join(MODELS_DIR, "fault_model.pkl")
FAULT_METADATA_PATH = os.path.join(MODELS_DIR, "fault_model_metadata.json")

VEHICLE_ID = "KA01-DEMO-2026"

SIMULATION_MODE = "SIMULATION"
REAL_MODE = "REAL_SENSOR"

VEHICLE_TYPES = [
    "Sedan", "SUV", "Hatchback", "EV", "Hybrid", "Sports Car", "Pickup", "Luxury Car",
]

# Ordered feature list used by both existing and new models.
MODEL_FEATURES = [
    "vehicle_age_years",
    "mileage_km",
    "ambient_temperature_c",
    "engine_temperature_c",
    "battery_voltage_v",
    "engine_rpm",
    "oil_pressure",
    "vibration_level",
]

# Extra readings monitored live but not present in the original dataset.
LIVE_SENSOR_FIELDS = [
    "engine_temperature_c",
    "engine_rpm",
    "battery_voltage_v",
    "oil_pressure",
    "fuel_level_pct",
    "vehicle_speed_kmh",
    "coolant_temperature_c",
    "vibration_level",
    "tire_pressure_psi",
    "brake_temperature_c",
    "ev_battery_health_pct",
    "motor_temperature_c",
]

SENSOR_SPECS = {
    "engine_temperature_c": {
        "label": "Engine temperature",
        "short": "Engine temp",
        "unit": "C",
        "icon": "TEMP",
        "min": 40.0,
        "max": 140.0,
        "normal": (80.0, 100.0),
        "warning": 100.0,
        "critical": 110.0,
        "direction": "high",
        "component": "Engine",
    },
    "engine_rpm": {
        "label": "Engine RPM",
        "short": "RPM",
        "unit": "rpm",
        "icon": "RPM",
        "min": 0.0,
        "max": 7000.0,
        "normal": (650.0, 3500.0),
        "warning": 4500.0,
        "critical": 5500.0,
        "direction": "high",
        "component": "Engine",
    },
    "battery_voltage_v": {
        "label": "Battery voltage",
        "short": "Battery",
        "unit": "V",
        "icon": "BAT",
        "min": 9.0,
        "max": 16.0,
        "normal": (12.0, 14.7),
        "warning": 12.0,
        "critical": 11.7,
        "high_warning": 14.8,
        "direction": "low",
        "component": "Battery",
    },
    "oil_pressure": {
        "label": "Oil pressure",
        "short": "Oil pressure",
        "unit": "psi",
        "icon": "OIL",
        "min": 0.0,
        "max": 80.0,
        "normal": (30.0, 65.0),
        "warning": 30.0,
        "critical": 25.0,
        "direction": "low",
        "component": "Engine",
    },
    "fuel_level_pct": {
        "label": "Fuel level",
        "short": "Fuel",
        "unit": "%",
        "icon": "FUEL",
        "min": 0.0,
        "max": 100.0,
        "normal": (15.0, 100.0),
        "warning": 15.0,
        "critical": 7.0,
        "direction": "low",
        "component": "Fuel",
    },
    "vehicle_speed_kmh": {
        "label": "Vehicle speed",
        "short": "Speed",
        "unit": "km/h",
        "icon": "SPD",
        "min": 0.0,
        "max": 240.0,
        "normal": (0.0, 120.0),
        "warning": 130.0,
        "critical": 160.0,
        "direction": "high",
        "component": "Drivetrain",
    },
    "coolant_temperature_c": {
        "label": "Coolant temperature",
        "short": "Coolant",
        "unit": "C",
        "icon": "COOL",
        "min": 40.0,
        "max": 130.0,
        "normal": (80.0, 103.0),
        "warning": 105.0,
        "critical": 112.0,
        "direction": "high",
        "component": "Cooling",
    },
    "vibration_level": {
        "label": "Engine vibration",
        "short": "Vibration",
        "unit": "mm/s",
        "icon": "VIB",
        "min": 0.0,
        "max": 12.0,
        "normal": (0.0, 4.0),
        "warning": 4.0,
        "critical": 5.0,
        "direction": "high",
        "component": "Engine",
    },
    "tire_pressure_psi": {
        "label": "Tire pressure",
        "short": "Tire pressure",
        "unit": "psi",
        "icon": "TIRE",
        "min": 15.0,
        "max": 50.0,
        "normal": (30.0, 36.0),
        "warning": 28.0,
        "critical": 24.0,
        "high_warning": 40.0,
        "direction": "low",
        "component": "Tires",
    },
    "brake_temperature_c": {
        "label": "Brake temperature",
        "short": "Brake temp",
        "unit": "C",
        "icon": "BRK",
        "min": 20.0,
        "max": 500.0,
        "normal": (40.0, 180.0),
        "warning": 260.0,
        "critical": 350.0,
        "direction": "high",
        "component": "Brakes",
    },
    "ev_battery_health_pct": {
        "label": "EV battery health",
        "short": "EV battery",
        "unit": "%",
        "icon": "EV",
        "min": 0.0,
        "max": 100.0,
        "normal": (75.0, 100.0),
        "warning": 70.0,
        "critical": 55.0,
        "direction": "low",
        "component": "EV System",
    },
    "motor_temperature_c": {
        "label": "Motor temperature",
        "short": "Motor temp",
        "unit": "C",
        "icon": "MTR",
        "min": 20.0,
        "max": 160.0,
        "normal": (30.0, 85.0),
        "warning": 100.0,
        "critical": 120.0,
        "direction": "high",
        "component": "EV System",
    },
}

RISK_COLORS = {
    "HEALTHY": "#16a34a",
    "LOW": "#16a34a",
    "WARNING": "#f59e0b",
    "MEDIUM": "#f59e0b",
    "CRITICAL": "#dc2626",
    "HIGH": "#dc2626",
    "EMERGENCY": "#7f1d1d",
}

SEVERITY_COLORS = {
    "INFO": "#2563eb",
    "WARNING": "#f59e0b",
    "CRITICAL": "#dc2626",
    "EMERGENCY": "#7f1d1d",
}


def now_str() -> str:
    """Return the current local time as a sortable ISO-like string."""
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def sensor_status(field: str, value: float | None) -> str:
    """Classify one sensor value as HEALTHY, WARNING, CRITICAL or UNKNOWN."""
    spec = SENSOR_SPECS.get(field)
    if spec is None or value is None:
        return "UNKNOWN"
    try:
        value = float(value)
        if math.isnan(value) or math.isinf(value):
            return "UNKNOWN"
    except (TypeError, ValueError):
        return "UNKNOWN"

    if spec["direction"] == "high":
        if value >= spec["critical"]:
            return "CRITICAL"
        if value >= spec["warning"]:
            return "WARNING"
        return "HEALTHY"

    if value <= spec["critical"]:
        return "CRITICAL"
    if value <= spec["warning"]:
        return "WARNING"
    high_warning = spec.get("high_warning")
    if high_warning is not None and value >= high_warning:
        return "WARNING"
    return "HEALTHY"


def format_value(field: str, value) -> str:
    """Format a sensor reading for display."""
    spec = SENSOR_SPECS.get(field, {})
    if value is None:
        return "--"
    try:
        number = float(value)
        if math.isnan(number) or math.isinf(number):
            return "--"
    except (TypeError, ValueError):
        return str(value)
    decimals = 0 if field in {"engine_rpm", "vehicle_speed_kmh", "brake_temperature_c", "motor_temperature_c"} else (2 if field == "battery_voltage_v" else 1)
    return f"{number:.{decimals}f} {spec.get('unit', '')}".strip()
