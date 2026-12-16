"""Tests for SQLite persistence and alert de-duplication."""

from modules import alert_manager, database
from modules.sensor_simulator import simulate_reading


def test_reading_prediction_diagnosis_round_trip():
    reading = simulate_reading("normal", seed=20)
    reading["session_id"] = database.start_session("SIMULATION", "test source")
    reading_id = database.insert_reading(reading)
    assert reading_id > 0
    assert len(database.get_readings(limit=10)) == 1

    prediction_id = database.insert_prediction({
        "timestamp": reading["timestamp"],
        "source_mode": "SIMULATION",
        "primary_fault": "No Fault Detected",
        "risk_level": "HEALTHY",
        "confidence": 0.99,
        "symptoms": ["none"],
        "causes": [],
        "actions": [],
        "rules": [],
        "explanation": "test explanation",
    })
    assert prediction_id > 0
    stored = database.get_predictions(limit=10)
    assert len(stored) == 1
    assert stored.iloc[0]["primary_fault"] == "No Fault Detected"

    diagnosis_id = database.insert_diagnosis({
        "source": "MANUAL_SYMPTOMS",
        "symptoms": "Battery warning light",
        "primary_fault": "Battery Failure",
        "risk_level": "WARNING",
        "confidence": 0.68,
        "result": {"primary_fault": "Battery Failure"},
    })
    assert diagnosis_id > 0
    assert len(database.get_diagnoses(limit=10)) == 1
    assert database.database_stats()["predictions"] == 1


def test_alert_deduplication_and_acknowledgement():
    critical = simulate_reading("mixed_critical", seed=21)
    first = alert_manager.evaluate_alerts(critical)
    second = alert_manager.evaluate_alerts(critical)
    assert first["new_count"] > 0
    assert second["new_count"] == 0
    assert second["total_triggered"] > 0

    active = database.get_active_alerts()
    assert len(active) == len(active.drop_duplicates(subset=["alert_key"]))
    assert int(active["occurrences"].max()) >= 2

    assert database.acknowledge_all_alerts() == len(active)
    assert database.get_active_alerts().empty
    assert alert_manager.alert_summary()["active"] == 0


def test_session_stop_records_timestamp():
    session_id = database.start_session("SIMULATION", "test", "notes")
    database.stop_session(session_id)
    row = database.get_sessions(limit=1).iloc[0]
    assert row["status"] == "STOPPED"
    assert row["stopped_at"]
