"""Tests for the stateful sensor simulator."""

from modules.config import LIVE_SENSOR_FIELDS
from modules.sensor_simulator import SCENARIOS, VehicleSimulator, simulate_reading


def test_all_scenarios_have_labels_and_readings():
    assert "normal" in SCENARIOS
    for key, spec in SCENARIOS.items():
        assert spec.get("label"), key
        reading = simulate_reading(key, seed=1)
        assert all(field in reading for field in LIVE_SENSOR_FIELDS)


def test_seeded_reading_is_reproducible():
    first = simulate_reading("normal", seed=42)
    second = simulate_reading("normal", seed=42)
    assert first == second


def test_scenario_affects_engine_temperature():
    normal = simulate_reading("normal", seed=3)
    overheating = simulate_reading("overheating", seed=3)
    assert overheating["engine_temperature_c"] > normal["engine_temperature_c"]


def test_stateful_simulator_drifts_and_sets_source():
    simulator = VehicleSimulator(scenario="normal", seed=5)
    first = simulator.step()
    for _ in range(8):
        second = simulator.step()
    assert first["source_mode"] == "SIMULATION"
    assert simulator.snapshot()["engine_temperature_c"] != first["engine_temperature_c"]
    assert simulator.snapshot()["engine_temperature_c"] > 0
