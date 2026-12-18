"""Pluggable sensor sources: simulated data now, OBD-II hardware later.

A :class:`SensorSource` is the only interface the rest of the application uses
to obtain readings. The simulated implementation never claims to be real, and
the OBD-II implementation returns ``None`` for values the adapter cannot
actually measure (oil pressure and vibration normally require extra sensors).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from .config import LIVE_SENSOR_FIELDS, REAL_MODE, SIMULATION_MODE, VEHICLE_ID, now_str
from .sensor_simulator import SCENARIOS, VehicleSimulator


class SensorSource(ABC):
    """Common interface for all vehicle data sources."""

    mode: str = "UNKNOWN"
    name: str = "Unknown source"
    description: str = ""

    @abstractmethod
    def connect(self) -> bool:
        """Try to open the data source. Return True on success."""

    @abstractmethod
    def disconnect(self) -> None:
        """Close the data source."""

    @abstractmethod
    def is_connected(self) -> bool:
        """Return the real connection state."""

    @abstractmethod
    def read(self) -> dict[str, Any] | None:
        """Return one reading, or None when no reading is available."""

    def status(self) -> str:
        return "CONNECTED" if self.is_connected() else "NOT CONNECTED"

    def available_sensors(self) -> list[str]:
        return list(LIVE_SENSOR_FIELDS)

    def unsupported_sensors(self) -> list[str]:
        return []


class SimulatedSensorSource(SensorSource):
    """Source backed by :class:`~modules.sensor_simulator.VehicleSimulator`."""

    mode = SIMULATION_MODE
    name = "Simulation generator"
    description = "Synthetic readings generated locally. Not connected to a vehicle."

    def __init__(
        self, scenario: str = "normal", seed: int | None = None,
        vehicle_id: str | None = None,
    ) -> None:
        self.simulator = VehicleSimulator(
            scenario=scenario, seed=seed, vehicle_id=vehicle_id
        )
        self._connected = False

    def connect(self) -> bool:
        self._connected = True
        return True

    def disconnect(self) -> None:
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    def set_scenario(self, scenario: str) -> None:
        self.simulator.set_scenario(scenario)

    def read(self) -> dict[str, Any] | None:
        if not self._connected:
            return None
        return self.simulator.step()


class ObdIiSensorSource(SensorSource):
    """Optional OBD-II adapter source using the ``obd`` (python-OBD) package.

    Standard OBD-II exposes engine RPM, vehicle speed and coolant temperature
    on most cars. Battery voltage can be approximated from the ELM327 supply
    voltage. Oil pressure, fuel percentage and vibration are not standard
    OBD-II PIDs on most vehicles and are therefore reported as unavailable
    instead of being invented.
    """

    mode = REAL_MODE
    name = "OBD-II adapter (python-OBD)"
    description = "Reads real PIDs from a connected ELM327-compatible adapter."

    _STANDARD_SENSORS = {
        "engine_rpm",
        "vehicle_speed_kmh",
        "coolant_temperature_c",
        "battery_voltage_v",
        "engine_temperature_c",
    }

    def __init__(self, port: str | None = None, baudrate: int | None = None) -> None:
        self.port = (port or "").strip() or None
        self.baudrate = baudrate
        self.connection: Any = None
        self.last_error = ""
        self._module = None

    def _load_library(self):
        if self._module is not None:
            return self._module
        try:
            import obd  # type: ignore

            self._module = obd
            return obd
        except Exception as exc:  # pragma: no cover - depends on local hardware
            self.last_error = (
                "python-OBD is not installed. Install it with `pip install obd` "
                "to use a real adapter."
            )
            self._module = False
            return None

    def connect(self) -> bool:
        obd = self._load_library()
        if obd is None:
            return False
        try:
            kwargs: dict[str, Any] = {}
            if self.port:
                kwargs["portstr"] = self.port
            if self.baudrate:
                kwargs["baudrate"] = self.baudrate
            self.connection = obd.OBD(**kwargs)
            connected = bool(self.connection.is_connected())
            if not connected:
                self.last_error = (
                    "No OBD-II adapter detected. Check the port, ignition state "
                    "and adapter pairing."
                )
            return connected
        except Exception as exc:  # pragma: no cover - hardware dependent
            self.last_error = f"Connection failed: {exc}"
            self.connection = None
            return False

    def disconnect(self) -> None:
        if self.connection is not None:
            try:
                self.connection.close()
            except Exception:
                pass
        self.connection = None

    def is_connected(self) -> bool:
        if self.connection is None:
            return False
        try:
            return bool(self.connection.is_connected())
        except Exception:
            return False

    def status(self) -> str:
        if self.is_connected():
            return "CONNECTED TO VEHICLE"
        if self.last_error:
            return self.last_error
        return "NOT CONNECTED — NO REAL VEHICLE DATA"

    def available_sensors(self) -> list[str]:
        return sorted(self._STANDARD_SENSORS)

    def unsupported_sensors(self) -> list[str]:
        return [
            field for field in LIVE_SENSOR_FIELDS if field not in self._STANDARD_SENSORS
        ]

    def _query(self, command_name: str) -> float | None:
        obd = self._module
        if not obd or self.connection is None:
            return None
        command = getattr(obd.commands, command_name, None)
        if command is None:
            return None
        try:
            response = self.connection.query(command, force=True)
            if response is None or response.is_null():
                return None
            return float(response.value.magnitude)
        except Exception:
            return None

    def read(self) -> dict[str, Any] | None:  # pragma: no cover - hardware dependent
        if not self.is_connected():
            return None
        rpm = self._query("RPM")
        speed = self._query("SPEED")
        coolant = self._query("COOLANT_TEMP")
        battery = self._query("ELM_VOLTAGE")

        reading: dict[str, Any] = {
            "timestamp": now_str(),
            "source_mode": REAL_MODE,
            "vehicle_id": "REAL_OBD_VEHICLE",
            "engine_rpm": rpm,
            "vehicle_speed_kmh": speed,
            "coolant_temperature_c": coolant,
            "engine_temperature_c": coolant,
            "battery_voltage_v": battery,
            # Not standard OBD-II PIDs: explicitly unavailable, never fabricated.
            "oil_pressure": None,
            "fuel_level_pct": self._query("FUEL_LEVEL"),
            "vibration_level": None,
            "coolant_level": "Unknown",
        }
        if all(
            reading[field] is None
            for field in ("engine_rpm", "vehicle_speed_kmh", "coolant_temperature_c")
        ):
            return None
        return reading


def source_label(source: SensorSource | None) -> str:
    """Return a display label that makes the data origin unambiguous."""
    if source is None or not source.is_connected():
        return "NO DATA SOURCE CONNECTED"
    if source.mode == SIMULATION_MODE:
        return "SIMULATED DATA — NOT A REAL VEHICLE"
    return "REAL SENSOR DATA — OBD-II CONNECTED"
