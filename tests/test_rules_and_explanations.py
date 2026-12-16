"""Tests for the expert system, model inference and explanation engine."""

from modules import prediction_model
from modules.explanation_engine import build_explanation
from modules.rule_engine import backward_chain, diagnose_symptoms, forward_chain
from modules.sensor_simulator import simulate_reading


def test_normal_reading_has_no_fault():
    reading = simulate_reading("normal", seed=10)
    result = forward_chain(reading)
    assert result["primary_fault"] == "No Fault Detected"
    assert result["risk_level"] == "HEALTHY"


def test_overheating_reading_triggers_rules_with_trace():
    reading = simulate_reading("overheating", seed=11)
    result = forward_chain(reading)
    assert result["primary_fault"] != "No Fault Detected"
    assert result["trace"], "rule trace must be recorded"
    triggered = [rule for rule in result["trace"] if rule["triggered"]]
    assert triggered
    assert all("conditions" in rule for rule in triggered)


def test_backward_chain_confirms_battery_fault():
    reading = simulate_reading("battery", seed=12)
    result = backward_chain(reading, goal="Battery Failure")
    assert result["confirmed"] is True
    assert result["evidence"]


def test_manual_symptom_diagnosis():
    result = diagnose_symptoms(["slow_crank", "battery_light"])
    assert result["primary_fault"]
    assert result["possible_faults"]
    assert 0 <= result["confidence"] <= 1


def test_model_returns_real_probabilities():
    reading = simulate_reading("normal", seed=13)
    result = prediction_model.predict(reading)
    assert result["fault_model_available"] is True
    known_classes = prediction_model.model_metrics()["per_class"]
    assert result["model_fault"] in known_classes
    probabilities = result["class_probabilities"]
    assert probabilities
    assert abs(sum(probabilities.values()) - 1.0) < 1e-6
    assert 0 <= (result["breakdown_probability"] or 0) <= 100


def test_explanation_structure_and_honesty():
    reading = simulate_reading("mixed_critical", seed=14)
    model_result = prediction_model.predict(reading)
    rules = forward_chain(reading)
    explanation = build_explanation(reading, model_result=model_result, rule_result=rules)
    for key in (
        "primary_fault", "risk_level", "confidence", "symptoms", "causes",
        "actions", "triggered_rules", "important_sensors", "contributing_factors",
        "reason", "explanation_text", "recommended_solution",
    ):
        assert key in explanation, key
    assert "not a confirmed mechanical failure" in explanation["explanation_text"]
    assert "not an exact SHAP attribution" in explanation["explanation_text"]
    assert explanation["confidence"] >= 0
