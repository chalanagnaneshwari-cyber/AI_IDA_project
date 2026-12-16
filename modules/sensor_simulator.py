"""Stateful, realistic sensor simulation for demonstration and testing.

The simulator keeps internal state between steps: values move towards scenario
targets with damped random walks instead of jumping to unrelated random values.
Sensor coupling (RPM/speed, RPM/oil pressure, temperature/coolant) is modelled
so the stream looks like a real vehicle. Every reading is explicitly labelled
as simulation data.
"""

from __future__ import annotations

import math
import random
from typing import Any

from .config import LIVE_SENSOR_FIELDS, SIMULATION_MODE, VEHICLE_ID, SENSOR_SPECS, now_str

BASE_VALUES = {
    "engine_temperature_c": 92.0,
    "engine_rpm": 1800.0,
    "battery_voltage_v": 13.4,
    "oil_pressure": 45.0,
    "fuel_level_pct": 65.0,
    "vehicle_speed_kmh": 70.0,
    "coolant_temperature_c": 96.0,
    "vibration_level": 1.6,
    "tire_pressure_psi": 33.0,
    "brake_temperature_c": 120.0,
    "ev_battery_health_pct": 92.0,
    "motor_temperature_c": 55.0,
}

# Target values for each demonstration scenario. Missing fields stay normal.
SCENARIOS: dict[str, dict[str, Any]] = {
    "normal": {"label": "Normal driving", "targets": {}},
    "city_drive": {
        "label": "City driving (stop and go)",
        "targets": {"vehicle_speed_kmh": 32.0, "engine_rpm": 1250.0, "engine_temperature_c": 97.0},
    },
    "highway": {
        "label": "Highway cruise",
        "targets": {"vehicle_speed_kmh": 105.0, "engine_rpm": 2600.0, "oil_pressure": 55.0},
    },
    "overheating": {
        "label": "Engine overheating",
        "targets": {
            "engine_temperature_c": 124.0,
            "coolant_temperature_c": 118.0,
            "vibration_level": 2.3,
        },
    },
    "cooling_failure": {
        "label": "Cooling system failure",
        "targets": {
            "engine_temperature_c": 115.0,
            "coolant_temperature_c": 119.0,
            "coolant_level": "Low",
        },
    },
    "battery": {
        "label": "Weak battery / starting risk",
        "targets": {"battery_voltage_v": 11.2, "engine_rpm": 900.0, "vehicle_speed_kmh": 0.0},
    },
    "alternator": {
        "label": "Alternator overcharging",
        "targets": {"battery_voltage_v": 15.2, "engine_rpm": 2400.0},
    },
    "oil": {
        "label": "Low engine oil pressure",
        "targets": {"oil_pressure": 17.0, "engine_temperature_c": 101.0},
    },
    "fuel": {
        "label": "Fuel system / low fuel",
        "targets": {"fuel_level_pct": 4.0, "engine_rpm": 1100.0},
    },
    "misfire": {
        "label": "Engine misfire",
        "targets": {"engine_rpm": 1450.0, "vibration_level": 6.8, "engine_temperature_c": 101.0},
    },
    "vibration": {
        "label": "Abnormal engine vibration",
        "targets": {"vibration_level": 7.4, "engine_rpm": 2400.0},
    },
    "tire_pressure": {
        "label": "Tire pressure abnormality",
        "targets": {"tire_pressure_psi": 21.0, "vehicle_speed_kmh": 60.0},
    },
    "brake_overheat": {
        "label": "Brake overheating",
        "targets": {"brake_temperature_c": 390.0, "vehicle_speed_kmh": 85.0},
    },
    "ev_battery": {
        "label": "EV battery health degradation",
        "targets": {"ev_battery_health_pct": 58.0, "motor_temperature_c": 112.0, "vehicle_speed_kmh": 55.0},
    },
    "mixed_critical": {
        "label": "Multiple critical faults",
        "targets": {
            "engine_temperature_c": 121.0,
            "coolant_temperature_c": 116.0,
            "battery_voltage_v": 11.1,
            "oil_pressure": 16.0,
            "vibration_level": 6.6,
            "fuel_level_pct": 5.0,
            "coolant_level": "Low",
        },
    },
    "demo_cycle": {
        "label": "Automatic demo cycle (normal → warning → critical)",
        "targets": {},
        "cycle": True,
    },
}

_CYCLE_ORDER = ["normal", "overheating", "battery", "oil", "vibration", "mixed_critical"]


class VehicleSimulator:
    """Generate a continuous stream of simulated vehicle readings."""

    def __init__(
        self,
        vehicle_id: str | None = None,
        scenario: str = "normal",
        seed: int | None = None,
        ramp_ticks: int = 18,
    ) -> None:
        self.vehicle_id = vehicle_id or VEHICLE_ID
        self.rng = random.Random(seed)
        self.ramp_ticks = max(4, int(ramp_ticks))
        self.tick = 0
        self.scenario = "normal"
        self.current = dict(BASE_VALUES)
        self.coolant_level = "Normal"
        self._cycle_index = 0
        self._cycle_elapsed = 0
        self.set_scenario(scenario)

    def set_scenario(self, scenario: str) -> None:
        """Switch the active scenario; ramping prevents unrealistic jumps."""
        if scenario not in SCENARIOS:
            scenario = "normal"
        self.scenario = scenario
        self.tick = 0
        self._cycle_index = 0
        self._cycle_elapsed = 0

    def reset(self, scenario: str | None = None) -> None:
        """Reset internal values to the normal baseline."""
        self.current = dict(BASE_VALUES)
        self.coolant_level = "Normal"
        self.tick = 0
        self._cycle_elapsed = 0
        if scenario is not None:
            self.set_scenario(scenario)

    def _active_targets(self) -> dict[str, Any]:
        config = SCENARIOS.get(self.scenario, SCENARIOS["normal"])
        if not config.get("cycle"):
            return dict(config.get("targets", {}))

        # Spend ~16 ticks per phase so the demo visibly passes through states.
        if self._cycle_elapsed >= 16:
            self._cycle_elapsed = 0
            self._cycle_index = (self._cycle_index + 1) % len(_CYCLE_ORDER)
            self.current = dict(BASE_VALUES)
            self.coolant_level = "Normal"
            self.tick = 0
        self._cycle_elapsed += 1
        return dict(SCENARIOS[_CYCLE_ORDER[self._cycle_index]].get("targets", {}))

    @staticmethod
    def _smooth(progress: float) -> float:
        progress = min(1.0, max(0.0, progress))
        return progress * progress * (3.0 - 2.0 * progress)

    def _target_value(self, field: str, targets: dict[str, Any]) -> float:
        base = BASE_VALUES[field]
        target = float(targets.get(field, base))
        progress = self._smooth(self.tick / self.ramp_ticks)
        return base + (target - base) * progress

    def step(self) -> dict[str, Any]:
        """Advance the simulation by one reading and return it."""
        self.tick += 1
        targets = self._active_targets()
        engine_target = self._target_value("engine_temperature_c", targets)
        coolant_target = self._target_value("coolant_temperature_c", targets)
        speed_target = self._target_value("vehicle_speed_kmh", targets)
        rpm_target = self._target_value("engine_rpm", targets)
        oil_target = self._target_value("oil_pressure", targets)
        battery_target = self._target_value("battery_voltage_v", targets)
        vibration_target = self._target_value("vibration_level", targets)
        fuel_target = self._target_value("fuel_level_pct", targets)

        # Light sinusoidal + random variation simulates load and road conditions.
        wobble = math.sin(self.tick / 6.0) * 0.35 + math.sin(self.tick / 17.0) * 0.2

        tire_target = self._target_value("tire_pressure_psi", targets)
        brake_target = self._target_value("brake_temperature_c", targets)
        ev_target = self._target_value("ev_battery_health_pct", targets)
        motor_target = self._target_value("motor_temperature_c", targets)
        desired = {
            "vehicle_speed_kmh": speed_target + wobble * 6.0,
            "engine_rpm": rpm_target + wobble * 110.0,
            "coolant_temperature_c": coolant_target + wobble * 0.8,
            "engine_temperature_c": engine_target + wobble * 1.1,
            "battery_voltage_v": battery_target + wobble * 0.08,
            "oil_pressure": oil_target + wobble * 1.5,
            "vibration_level": vibration_target + abs(wobble) * 0.16,
            "fuel_level_pct": max(0.0, fuel_target - self.tick * 0.002),
            "tire_pressure_psi": tire_target + wobble * 0.2,
            "brake_temperature_c": brake_target + abs(wobble) * 8.0,
            "ev_battery_health_pct": ev_target,
            "motor_temperature_c": motor_target + abs(wobble) * 2.0,
        }

        noise_scale = {
            "engine_temperature_c": 0.35,
            "engine_rpm": 35.0,
            "battery_voltage_v": 0.035,
            "oil_pressure": 0.6,
            "fuel_level_pct": 0.02,
            "vehicle_speed_kmh": 1.6,
            "coolant_temperature_c": 0.4,
            "vibration_level": 0.09,
            "tire_pressure_psi": 0.08,
            "brake_temperature_c": 1.8,
            "ev_battery_health_pct": 0.01,
            "motor_temperature_c": 0.6,
        }

        for field in LIVE_SENSOR_FIELDS:
            spec = SENSOR_SPECS[field]
            current = self.current[field]
            alpha = 0.28 if field != "fuel_level_pct" else 1.0
            noise = self.rng.gauss(0.0, noise_scale[field])
            updated = current + alpha * (desired[field] - current) + noise
            self.current[field] = min(spec["max"], max(spec["min"], updated))

        # Sensor coupling: oil pressure should rise with RPM, drop with low oil.
        rpm_ratio = self.current["engine_rpm"] / 1800.0
        self.current["oil_pressure"] = min(
            SENSOR_SPECS["oil_pressure"]["max"],
            max(
                SENSOR_SPECS["oil_pressure"]["min"],
                self.current["oil_pressure"] * (0.85 + 0.15 * min(rpm_ratio, 2.0)),
            ),
        )
        # Brake temperature rises with speed/load and cools when slow.
        speed_factor = self.current["vehicle_speed_kmh"] / 120.0
        self.current["brake_temperature_c"] = min(
            SENSOR_SPECS["brake_temperature_c"]["max"],
            max(35.0, self.current["brake_temperature_c"] * 0.92 + (90 + speed_factor * 120) * 0.08 + self.rng.gauss(0, 2.0)),
        )
        # Motor temp tracks load/speed for EV/hybrid style monitoring.
        self.current["motor_temperature_c"] = min(
            SENSOR_SPECS["motor_temperature_c"]["max"],
            max(25.0, self.current["motor_temperature_c"] * 0.93 + (45 + speed_factor * 55) * 0.07 + self.rng.gauss(0, 1.0)),
        )
        # EV battery health drifts slowly (no fake jumps).
        self.current["ev_battery_health_pct"] = min(100.0, max(40.0, self.current["ev_battery_health_pct"] - self.rng.uniform(0.0, 0.003)))
        # Tire pressure varies slightly with temperature/load.
        self.current["tire_pressure_psi"] = min(
            SENSOR_SPECS["tire_pressure_psi"]["max"],
            max(SENSOR_SPECS["tire_pressure_psi"]["min"], self.current["tire_pressure_psi"] + self.rng.gauss(0, 0.05)),
        )

        low_coolant = str(targets.get("coolant_level", "")).lower() == "low"
        hot_coolant = self.current["coolant_temperature_c"] > 112
        self.coolant_level = "Low" if (low_coolant or hot_coolant) else "Normal"

        reading: dict[str, Any] = {
            "timestamp": now_str(),
            "source_mode": SIMULATION_MODE,
            "vehicle_id": self.vehicle_id,
            "scenario": self.scenario,
            "coolant_level": self.coolant_level,
        }
        for field in LIVE_SENSOR_FIELDS:
            decimals = 0 if field in {"engine_rpm", "vehicle_speed_kmh", "brake_temperature_c", "motor_temperature_c"} else 2
            reading[field] = round(float(self.current[field]), decimals)
        return reading

    def snapshot(self) -> dict[str, Any]:
        """Return the current state without advancing it."""
        return {field: self.current[field] for field in LIVE_SENSOR_FIELDS}


def simulate_reading(
    scenario: str = "normal", seed: int | None = None, vehicle_id: str | None = None
) -> dict[str, Any]:
    """Convenience helper used by tests and the one-shot button."""
    simulator = VehicleSimulator(
        scenario=scenario, seed=seed, ramp_ticks=4, vehicle_id=vehicle_id
    )
    for _ in range(8):
        reading = simulator.step()
    return reading
