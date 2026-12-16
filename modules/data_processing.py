"""Dataset loading, input validation and vehicle-health calculations."""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd

from .config import DATASET_PATH, LIVE_SENSOR_FIELDS, MODEL_FEATURES, SENSOR_SPECS, sensor_status

# Canonical fault names used by the model, rules and explanations.
FAULT_LABELS = {
    "no breakdown": "No Fault Detected",
    "engine overheating": "Engine Overheating",
    "battery failure": "Battery Failure",
    "low oil pressure": "Low Oil Pressure",
    "engine vibration issue": "Abnormal Vibration",
}

ALL_FAULTS = [
    "No Fault Detected",
    "Engine Overheating",
    "Battery Failure",
    "Low Oil Pressure",
    "Cooling System Failure",
    "Alternator Problem",
    "Fuel System Problem",
    "Engine Misfire",
    "Abnormal Vibration",
]

DEFAULT_VEHICLE = {
    "vehicle_age_years": 5,
    "mileage_km": 50000,
    "ambient_temperature_c": 30.0,
}

HEALTH_WEIGHTS = {
    "engine_temperature_c": 1.3,
    "coolant_temperature_c": 1.2,
    "oil_pressure": 1.3,
    "battery_voltage_v": 1.0,
    "vibration_level": 1.0,
    "fuel_level_pct": 0.6,
    "engine_rpm": 0.7,
    "vehicle_speed_kmh": 0.3,
}


def load_dataset(path: str = DATASET_PATH) -> pd.DataFrame:
    """Load and normalise the existing project dataset.

    Missing numeric values are median-filled and text labels are trimmed and
    lower-cased. The original CSV file is never modified.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"Dataset not found: {path}")

    frame = pd.read_csv(path)
    for column in frame.columns:
        if frame[column].dtype == object or str(frame[column].dtype) == "str":
            frame[column] = frame[column].astype("string").str.strip().str.lower()

    for column in MODEL_FEATURES + ["fuel_level_pct", "coolant_temperature_c"]:
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
            frame[column] = frame[column].fillna(frame[column].median())

    if "breakdown_occurred" in frame.columns:
        frame["breakdown_occurred_binary"] = (
            frame["breakdown_occurred"]
            .astype(str)
            .str.strip()
            .str.lower()
            .map({"yes": 1, "1": 1, "true": 1, "no": 0, "0": 0, "false": 0})
            .fillna(0)
            .astype(int)
        )

    if "breakdown_type" in frame.columns:
        frame["fault_label"] = (
            frame["breakdown_type"]
            .astype(str)
            .str.strip()
            .str.lower()
            .map(FAULT_LABELS)
            .fillna("No Fault Detected")
        )
    return frame


def numeric_value(reading: dict[str, Any], field: str, default: float = 0.0) -> float:
    """Safely read a numeric value from a possibly incomplete reading."""
    try:
        value = float(reading.get(field, default))
        if np.isnan(value) or np.isinf(value):
            return float(default)
        return value
    except (TypeError, ValueError):
        return float(default)


def reading_to_model_frame(
    reading: dict[str, Any], vehicle: dict[str, Any] | None = None
) -> pd.DataFrame:
    """Build the exact feature frame expected by the trained models."""
    profile = {**DEFAULT_VEHICLE, **(vehicle or {})}
    row: dict[str, float] = {}
    for feature in MODEL_FEATURES:
        if feature in reading and reading[feature] is not None:
            row[feature] = numeric_value(reading, feature, profile.get(feature, 0))
        else:
            row[feature] = numeric_value(profile, feature, 0)
        spec = SENSOR_SPECS.get(feature)
        if spec:
            row[feature] = float(np.clip(row[feature], spec["min"], spec["max"]))
    return pd.DataFrame([row], columns=MODEL_FEATURES)


def reading_from_form(values: dict[str, Any]) -> dict[str, Any]:
    """Normalise a Streamlit form payload into a reading dictionary."""
    reading: dict[str, Any] = {}
    for field in LIVE_SENSOR_FIELDS:
        reading[field] = numeric_value(values, field, 0.0)
    reading["coolant_level"] = values.get("coolant_level", "Normal")
    return reading


def sensor_health(reading: dict[str, Any]) -> float:
    """Return a 0-100 health score based only on threshold statuses."""
    total_weight = 0.0
    penalty = 0.0
    for field, weight in HEALTH_WEIGHTS.items():
        status = sensor_status(field, reading.get(field))
        points = {"HEALTHY": 0.0, "WARNING": 0.45, "CRITICAL": 1.0}.get(status, 0.0)
        penalty += weight * points
        total_weight += weight
    if total_weight == 0:
        return 100.0
    return round(100.0 * (1.0 - penalty / total_weight), 1)


def overall_health(reading: dict[str, Any], breakdown_probability: float | None) -> float:
    """Blend threshold-based health with the model's breakdown probability."""
    base = sensor_health(reading)
    if breakdown_probability is None:
        return base
    probability = float(np.clip(breakdown_probability, 0.0, 100.0))
    return round(0.65 * base + 0.35 * (100.0 - probability), 1)


def risk_level(probability: float) -> str:
    """Map a breakdown probability to a display risk level."""
    if probability >= 60:
        return "CRITICAL"
    if probability >= 30:
        return "WARNING"
    return "HEALTHY"


def issue_count(reading: dict[str, Any]) -> int:
    """Count sensors currently in warning or critical condition."""
    return sum(
        1
        for field in LIVE_SENSOR_FIELDS
        if sensor_status(field, reading.get(field)) in {"WARNING", "CRITICAL"}
    )
