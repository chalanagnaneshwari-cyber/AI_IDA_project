"""Automatic alert generation with severity, timestamps and de-duplication."""

from __future__ import annotations

from typing import Any

from . import database
from .config import SENSOR_SPECS, format_value, sensor_status

_ALERT_MESSAGES = {
    "engine_temperature_c": {
        "CRITICAL": "Engine temperature is critically high — stop safely and check the cooling system.",
        "WARNING": "Engine temperature is above the normal operating range.",
    },
    "coolant_temperature_c": {
        "CRITICAL": "Coolant temperature is critically high — cooling system inspection advised.",
        "WARNING": "Coolant temperature is elevated.",
    },
    "battery_voltage_v": {
        "CRITICAL": "Battery voltage is critically low — starting risk.",
        "WARNING": "Battery voltage is outside the normal range.",
    },
    "oil_pressure": {
        "CRITICAL": "Oil pressure is critically low — stop the engine when safe.",
        "WARNING": "Oil pressure is below the normal range.",
    },
    "fuel_level_pct": {
        "CRITICAL": "Fuel level is critically low — refuel immediately.",
        "WARNING": "Fuel level is low.",
    },
    "vibration_level": {
        "CRITICAL": "Abnormal engine vibration detected.",
        "WARNING": "Engine vibration is above the normal range.",
    },
    "engine_rpm": {
        "WARNING": "Engine speed is high - ease off the accelerator.",
        "CRITICAL": "Engine speed is critically high.",
    },
    "tire_pressure_psi": {
        "WARNING": "Tire pressure is outside the normal range - check tires soon.",
        "CRITICAL": "Tire pressure is critically abnormal - stop safely and inspect tires.",
    },
    "brake_temperature_c": {
        "WARNING": "Brake temperature is elevated - avoid hard braking and allow cooling.",
        "CRITICAL": "Brake temperature is critically high - stop safely and let brakes cool.",
    },
    "ev_battery_health_pct": {
        "WARNING": "EV battery health is below the recommended range - plan service.",
        "CRITICAL": "EV battery health is critically low - service the EV battery system.",
    },
    "motor_temperature_c": {
        "WARNING": "Motor temperature is elevated - reduce load and monitor.",
        "CRITICAL": "Motor temperature is critically high - stop safely and allow cooling.",
    },
}


def evaluate_alerts(
    reading: dict[str, Any],
    source_mode: str = "SIMULATION",
    cooldown_seconds: int = 120,
    vehicle_id: str | None = None,
) -> dict[str, Any]:
    """Check a reading against thresholds and persist new/updated alerts.

    Repeated identical alerts inside the cooldown window are aggregated in the
    database instead of flooding the dashboard.
    """
    triggered: list[dict[str, Any]] = []
    for field, messages in _ALERT_MESSAGES.items():
        status = sensor_status(field, reading.get(field))
        if status not in messages:
            continue
        value_text = format_value(field, reading.get(field))
        high_charging = (
            field == "battery_voltage_v"
            and status == "WARNING"
            and reading.get("battery_voltage_v", 0) > 14.7
        )
        message = (
            "Charging voltage is high — alternator/regulator check advised."
            if high_charging else messages[status]
        )
        key = f"{field}:{status}:{'HIGH' if high_charging else 'LOW'}"
        alert_id, created = database.create_alert(
            severity=status,
            alert_key=key,
            sensor=SENSOR_SPECS[field]["label"],
            message=message,
            value=value_text,
            source_mode=source_mode,
            cooldown_seconds=cooldown_seconds,
            vehicle_id=vehicle_id,
        )
        triggered.append({
            "id": alert_id,
            "severity": status,
            "sensor": SENSOR_SPECS[field]["label"],
            "message": message,
            "value": value_text,
            "alert_key": key,
            "source_mode": source_mode,
            "created_new": created,
        })
    return {
        "alerts": triggered,
        "new_count": sum(1 for item in triggered if item["created_new"]),
        "total_triggered": len(triggered),
    }


def alert_summary(vehicle_id: str | None = None) -> dict[str, int]:
    """Return active alert counts by severity."""
    frame = database.get_active_alerts(vehicle_id=vehicle_id)
    if frame.empty:
        return {"active": 0, "CRITICAL": 0, "WARNING": 0, "INFO": 0}
    counts = frame["severity"].value_counts().to_dict()
    return {
        "active": int(len(frame)),
        "CRITICAL": int(counts.get("CRITICAL", 0)),
        "WARNING": int(counts.get("WARNING", 0)),
        "INFO": int(counts.get("INFO", 0)),
    }
