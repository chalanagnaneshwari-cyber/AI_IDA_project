"""Explainable AI layer: combine model output, rules and sensor evidence.

The module produces a structured explanation for every prediction: detected
symptoms, important readings, triggered rules, contributing factors, the
reason for the result and recommended actions. Model contributions use the
fitted Random Forest's global feature importances combined with threshold
status; this is a transparent heuristic and is labelled as such (it is not
SHAP and is not presented as an exact per-prediction attribution).
"""

from __future__ import annotations

from typing import Any

from . import prediction_model
from .config import SENSOR_SPECS, format_value, sensor_status
from .data_processing import risk_level
from .rule_engine import forward_chain

FAULT_GUIDANCE: dict[str, dict[str, list[str]]] = {
    "Engine Overheating": {
        "causes": ["Low coolant level", "Cooling fan or radiator fault", "Thermostat fault"],
        "actions": ["Stop the vehicle safely", "Let the engine cool", "Inspect the cooling system"],
    },
    "Battery Failure": {
        "causes": ["Discharged or ageing battery", "Loose terminals", "Charging system fault"],
        "actions": ["Check and charge the battery", "Inspect terminals", "Test the charging system"],
    },
    "Low Oil Pressure": {
        "causes": ["Low oil level", "Oil leak", "Worn oil pump"],
        "actions": ["Stop the engine", "Check the oil level", "Have oil pressure tested"],
    },
    "Cooling System Failure": {
        "causes": ["Coolant leak", "Radiator blockage", "Water pump or fan fault"],
        "actions": ["Check coolant level when cold", "Inspect hoses and radiator", "Do not open a hot radiator cap"],
    },
    "Alternator Problem": {
        "causes": ["Faulty voltage regulator", "Slipped alternator belt", "Ageing alternator"],
        "actions": ["Measure charging voltage", "Inspect the belt", "Have the alternator tested"],
    },
    "Fuel System Problem": {
        "causes": ["Low fuel", "Blocked fuel filter", "Weak fuel pump"],
        "actions": ["Refuel if necessary", "Check the fuel filter", "Inspect fuel pressure"],
    },
    "Engine Misfire": {
        "causes": ["Worn spark plugs", "Ignition coil fault", "Injector problem"],
        "actions": ["Scan OBD-II fault codes", "Inspect plugs and coils", "Avoid heavy load until checked"],
    },
    "Abnormal Vibration": {
        "causes": ["Loose engine mount", "Unbalanced component", "Accessory fault"],
        "actions": ["Inspect engine mounts", "Check rotating components", "Avoid high speed until inspected"],
    },
    "No Fault Detected": {
        "causes": [],
        "actions": ["Continue routine monitoring", "Follow the scheduled maintenance plan"],
    },
}


def resolve_diagnosis(
    model_result: dict[str, Any] | None, rule_result: dict[str, Any] | None
) -> dict[str, Any]:
    """Reconcile model and rule outputs with explicit, deterministic rules."""
    model_result = model_result or {}
    rule_result = rule_result or {}
    rule_fault = rule_result.get("primary_fault") or "No Fault Detected"
    rule_confidence = float(rule_result.get("confidence") or 0.0)
    model_fault = model_result.get("model_fault") or "No Fault Detected"
    model_confidence = float(model_result.get("model_confidence") or 0.0)
    probability = model_result.get("breakdown_probability")
    notes: list[str] = []

    if rule_fault != "No Fault Detected":
        if model_fault == rule_fault:
            primary = rule_fault
            confidence = min(0.95, 0.60 * rule_confidence + 0.40 * model_confidence + 0.05)
            agreement = "Model and diagnostic rules agree."
        else:
            primary = rule_fault
            confidence = rule_confidence
            agreement = (
                f"Rules take priority for this reading because a sensor threshold was crossed. "
                f"The classifier suggested '{model_fault}' instead; both are shown for review."
            )
            notes.append(f"Model suggestion: {model_fault} ({model_confidence * 100:.0f}% confidence).")
    elif model_fault != "No Fault Detected" and model_confidence >= 0.55:
        primary = model_fault
        confidence = round(model_confidence * 0.70, 2)
        agreement = (
            "No threshold rule was triggered. This is a model-only hypothesis and "
            "should be verified with additional evidence."
        )
        notes.append("No rule corroborates this prediction; treat it as a hypothesis.")
    else:
        primary = "No Fault Detected"
        confidence = max(rule_confidence, model_confidence)
        agreement = "Neither the model nor the diagnostic rules indicate a fault for this reading."

    risk = rule_result.get("risk_level")
    if not risk:
        risk = risk_level(probability) if probability is not None else "HEALTHY"
    return {
        "primary_fault": primary,
        "confidence": round(float(confidence), 2),
        "risk_level": risk,
        "agreement": agreement,
        "notes": notes,
        "model_fault": model_fault,
        "rule_fault": rule_fault,
    }


def _important_sensors(reading: dict[str, Any], limit: int = 4) -> list[dict[str, Any]]:
    importances = dict(prediction_model.feature_importance())
    entries: list[dict[str, Any]] = []
    for field, spec in SENSOR_SPECS.items():
        value = reading.get(field)
        if field not in importances:
            continue
        status = sensor_status(field, value)
        factor = {"CRITICAL": 1.0, "WARNING": 0.5, "HEALTHY": 0.08, "UNKNOWN": 0.0}[status]
        entries.append({
            "field": field,
            "label": spec["label"],
            "icon": spec["icon"],
            "value": format_value(field, value),
            "status": status,
            "importance": round(importances[field], 4),
            "contribution": round(importances[field] * factor, 4),
        })
    total = sum(item["contribution"] for item in entries) or 1.0
    for item in entries:
        item["share_pct"] = round(100.0 * item["contribution"] / total, 1)
    entries.sort(key=lambda item: item["contribution"], reverse=True)
    return entries[:limit]


def build_explanation(
    reading: dict[str, Any],
    vehicle: dict[str, Any] | None = None,
    model_result: dict[str, Any] | None = None,
    rule_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create the full explanation structure for one prediction."""
    model_result = model_result or {}
    rule_result = rule_result or forward_chain(reading)
    resolution = resolve_diagnosis(model_result, rule_result)
    fault = resolution["primary_fault"]
    guidance = FAULT_GUIDANCE.get(fault, FAULT_GUIDANCE["No Fault Detected"])

    symptoms = list(rule_result.get("symptoms") or [])
    if not symptoms:
        symptoms = ["No threshold-based symptom was detected in the current readings."]

    causes = list(rule_result.get("causes") or guidance["causes"])
    actions = list(rule_result.get("actions") or guidance["actions"])

    triggered_rules = [
        item for item in (rule_result.get("trace") or []) if item.get("triggered")
    ]
    important = _important_sensors(reading)
    factors = []
    for sensor in important:
        if sensor["status"] in {"WARNING", "CRITICAL"}:
            factors.append(
                f"{sensor['label']} is {sensor['status'].lower()} at {sensor['value']} "
                f"(model importance {sensor['importance']:.3f}, heuristic share "
                f"{sensor['share_pct']:.0f}%)."
            )
    for rule in triggered_rules[:4]:
        passed = ", ".join(c["label"] for c in rule["conditions"] if c["passed"])
        factors.append(f"Rule {rule['rule_id']} matched: {passed}.")

    reason_parts = []
    if rule_result.get("reason"):
        reason_parts.append(rule_result["reason"])
    reason_parts.append(resolution["agreement"])
    reason = " ".join(reason_parts)

    probability = model_result.get("breakdown_probability")
    probability_text = (
        f"{probability:.1f}%" if isinstance(probability, (int, float)) else "not available"
    )
    explanation_text = "\n".join([
        f"Predicted problem (possible): {fault}",
        f"Risk level: {resolution['risk_level']} | Confidence: {resolution['confidence']:.0%}",
        f"Breakdown probability from model: {probability_text}",
        "",
        "Detected symptoms:",
        *[f"  - {item}" for item in symptoms],
        "",
        "Important sensor readings:",
        *[f"  - {item['label']}: {item['value']} [{item['status']}]" for item in important],
        "",
        "Triggered rules:",
        *([f"  - {rule['rule_id']}: {rule['reason']}" for rule in triggered_rules]
          or ["  - None"]),
        "",
        "Main contributing factors:",
        *[f"  - {item}" for item in factors],
        "",
        f"Reason: {reason}",
        "",
        "Possible causes:",
        *[f"  - {item}" for item in causes],
        "",
        "Recommended actions:",
        *[f"  - {item}" for item in actions],
        "",
        "Note: This is an evidence-based hypothesis, not a confirmed mechanical failure. "
        "Contribution shares are a heuristic based on global model importance and "
        "threshold status, not an exact SHAP attribution.",
    ])

    return {
        **resolution,
        "symptoms": symptoms,
        "important_sensors": important,
        "triggered_rules": triggered_rules,
        "all_rule_trace": rule_result.get("trace", []),
        "contributing_factors": factors,
        "reason": reason,
        "causes": causes,
        "actions": actions,
        "recommended_solution": actions,
        "breakdown_probability": probability,
        "class_probabilities": model_result.get("class_probabilities", {}),
        "explanation_text": explanation_text,
        "model_notes": model_result.get("notes", []),
    }
