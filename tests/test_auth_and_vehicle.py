"""Tests for account registration, login, recovery and vehicle profiles."""

from __future__ import annotations

import pytest

from modules import auth, database
from modules.config import SIMULATION_MODE


def test_hash_password_is_salted_and_verified():
    first = auth.hash_password("car12345")
    second = auth.hash_password("car12345")
    assert first != second
    assert auth.verify_password("car12345", first)
    assert not auth.verify_password("wrongpass", first)
    assert not auth.verify_password("car12345", "not-a-hash")


def test_register_login_and_duplicate_email():
    user = auth.register("Ananya Rao", "Ananya@Example.com", "car12345", "car12345")
    assert user["email"] == "ananya@example.com"
    assert user["username"] == "ananyarao"

    stored = database.get_user_by_email("ananya@example.com")
    assert stored["name"] == "Ananya Rao"
    assert stored["password_hash"] != "car12345"

    assert auth.authenticate("ananya@example.com", "car12345")["id"] == user["id"]
    assert auth.authenticate("ananyarao", "car12345")["id"] == user["id"]
    assert auth.authenticate("ananyarao", "wrongpass") is None

    with pytest.raises(auth.AuthError, match="already registered"):
        auth.register("Other Person", "ananya@example.com", "car12345", "car12345")


def test_registration_validation():
    with pytest.raises(auth.AuthError, match="full name"):
        auth.register("A", "a@example.com", "car12345", "car12345")
    with pytest.raises(auth.AuthError, match="valid email"):
        auth.register("Ananya Rao", "not-an-email", "car12345", "car12345")
    with pytest.raises(auth.AuthError, match="at least 8"):
        auth.register("Ananya Rao", "a@example.com", "short", "short")
    with pytest.raises(auth.AuthError, match="do not match"):
        auth.register("Ananya Rao", "a@example.com", "car12345", "different1")


def test_forgot_username_and_password_reset():
    user = auth.register("Ravi Kumar", "ravi@example.com", "car12345", "car12345")

    assert auth.find_username("ravi@example.com")["username"] == user["username"]
    assert auth.find_username("unknown@example.com") is None

    with pytest.raises(auth.AuthError, match="do not match"):
        auth.reset_password("ravi@example.com", "someoneelse", "newpass123", "newpass123")

    changed = auth.reset_password("ravi@example.com", user["username"], "newpass123", "newpass123")
    assert changed["username"] == user["username"]
    assert auth.authenticate("ravi@example.com", "car12345") is None
    assert auth.authenticate("ravi@example.com", "newpass123") is not None


def test_multiple_vehicles_and_active_switching():
    user = auth.register("Meera Iyer", "meera@example.com", "car12345", "car12345")

    assert database.get_active_vehicle(user["id"]) is None
    first_id = database.add_vehicle(user["id"], {
        "brand": "Maruti Suzuki", "model": "Swift", "vehicle_number": "KA01 AB 1234",
        "manufacture_year": 2020, "mileage_km": 42000,
    })
    active = database.get_active_vehicle(user["id"])
    assert active["id"] == first_id
    assert active["brand"] == "Maruti Suzuki"

    second_id = database.add_vehicle(user["id"], {
        "brand": "Toyota", "model": "Baleno", "vehicle_number": "KA53 GV 2006",
        "manufacture_year": 2022, "mileage_km": 18000,
    })
    assert len(database.get_vehicles(user["id"])) == 2
    assert database.get_active_vehicle(user["id"])["id"] == first_id

    database.set_active_vehicle(user["id"], second_id)
    assert database.get_active_vehicle(user["id"])["id"] == second_id
    assert database.get_vehicle(second_id, user["id"])["brand"] == "Toyota"

    database.update_vehicle(user["id"], second_id, {
        "brand": "Toyota", "model": "Baleno", "vehicle_number": "KA53 GV 2006",
        "mileage_km": 25000,
    })
    assert database.get_vehicle(second_id, user["id"])["mileage_km"] == 25000
    assert auth.vehicle_label(dict(database.get_vehicle(second_id))) == (
        "Toyota Baleno · KA53 GV 2006"
    )

    database.delete_vehicle(user["id"], second_id)
    assert database.get_vehicle(second_id, user["id"]) is None
    assert database.get_active_vehicle(user["id"])["id"] == first_id


def test_first_account_is_admin():
    first = auth.register("Admin User", "admin@example.com", "car12345", "car12345")
    other = auth.register("Normal User", "normal@example.com", "car12345", "car12345")
    assert first["is_admin"] is True
    assert other["is_admin"] is False
    assert auth.authenticate("admin@example.com", "car12345")["is_admin"] is True


def test_generated_username_is_unique():
    first = auth.register("Same Name", "one@example.com", "car12345", "car12345")
    second = auth.register("Same Name", "two@example.com", "car12345", "car12345")
    assert first["username"] != second["username"]


def test_current_vehicle_number(monkeypatch):
    assert auth.current_vehicle_number() is None
    monkeypatch.setattr(
        auth, "current_vehicle", lambda: {"vehicle_number": "KA53GV3618"}
    )
    assert auth.current_vehicle_number() == "KA53GV3618"


def test_simulator_uses_saved_vehicle_number():
    from modules.sensor_simulator import VehicleSimulator, simulate_reading

    simulator = VehicleSimulator(vehicle_id="KA53GV3618", scenario="normal", seed=1)
    assert simulator.step()["vehicle_id"] == "KA53GV3618"
    assert simulate_reading(vehicle_id="KA53GV3618")["vehicle_id"] == "KA53GV3618"


def test_demo_tagged_history_is_relabelled():
    from modules.config import VEHICLE_ID

    database.insert_reading({"source_mode": "SIMULATION"})
    database.insert_prediction({"source_mode": "MANUAL", "vehicle_id": VEHICLE_ID})
    assert database.relabel_demo_vehicle("KA53GV3618") == 2
    assert set(database.get_readings()["vehicle_id"]) == {"KA53GV3618"}
    assert set(database.get_predictions()["vehicle_id"]) == {"KA53GV3618"}
    assert database.relabel_demo_vehicle("KA53GV3618") == 0

    # Changing the saved number retags the user's older records too.
    assert database.relabel_vehicle("KA53GV3618", "KA53GV2006") == 2
    assert set(database.get_readings()["vehicle_id"]) == {"KA53GV2006"}
    assert set(database.get_predictions()["vehicle_id"]) == {"KA53GV2006"}


def test_admin_can_delete_account_and_linked_records():
    user = auth.register("Delete Me", "delete@example.com", "car12345", "car12345")
    vehicle_id = database.add_vehicle(user["id"], {"brand": "Test", "vehicle_number": "DEL123"})
    database.add_service(user["id"], vehicle_id, {
        "service_date": "2026-01-01", "service_type": "Oil change",
    })
    database.add_fuel(user["id"], vehicle_id, {"fill_date": "2026-01-01", "litres": 10})
    database.log_notification(
        user["id"], "email", "delete@example.com", "test", "CRITICAL", "test", "sent"
    )
    database.delete_user(user["id"])
    assert database.get_user(user["id"]) is None
    assert database.get_vehicles(user["id"]) == []
    assert database.get_services(user["id"]).empty
    assert database.get_fuel_log(user["id"]).empty
    assert database.get_notification_log(user["id"]).empty


def test_service_and_fuel_logs():
    user = auth.register("Dev Patel", "dev@example.com", "car12345", "car12345")
    vehicle_id = database.add_vehicle(user["id"], {"brand": "Honda", "mileage_km": 20000})

    database.add_service(user["id"], vehicle_id, {
        "service_date": "2026-01-10", "service_type": "Oil change",
        "odometer_km": 20000, "cost": 1200, "next_due_km": 25000,
    })
    services = database.get_services(user["id"], vehicle_id)
    assert len(services) == 1
    assert services.iloc[0]["service_type"] == "Oil change"

    database.add_fuel(user["id"], vehicle_id, {
        "fill_date": "2026-01-12", "odometer_km": 20400,
        "litres": 30, "amount": 3000, "fuel_type": "Petrol",
    })
    fills = database.get_fuel_log(user["id"], vehicle_id)
    assert len(fills) == 1
    assert float(fills.iloc[0]["litres"]) == 30

    database.delete_service(user["id"], int(services.iloc[0]["id"]))
    database.delete_fuel(user["id"], int(fills.iloc[0]["id"]))
    assert database.get_services(user["id"]).empty
    assert database.get_fuel_log(user["id"]).empty


def test_notification_settings_and_cooldown():
    user = auth.register("Anu Rao", "anu@example.com", "car12345", "car12345")
    defaults = database.get_notification_settings(user["id"])
    assert defaults["min_severity"] == "CRITICAL"
    assert defaults["email_enabled"] == 0

    database.save_notification_settings(user["id"], {
        "min_severity": "WARNING", "email_enabled": 1,
        "email_to": "anu@example.com", "smtp_host": "smtp.example.com",
    })
    saved = database.get_notification_settings(user["id"])
    assert saved["email_enabled"] == 1
    assert saved["smtp_port"] == 587

    assert database.should_notify(user["id"], "oil_pressure:CRITICAL")
    database.log_notification(
        user["id"], "email", "anu@example.com", "oil_pressure:CRITICAL",
        "CRITICAL", "Low oil pressure", "sent",
    )
    assert not database.should_notify(user["id"], "oil_pressure:CRITICAL")
    assert len(database.get_notification_log(user["id"])) == 1


def test_trip_summary_from_session():
    user = auth.register("Kiran Rao", "kiran@example.com", "car12345", "car12345")
    vehicle_id = database.add_vehicle(user["id"], {
        "brand": "Hyundai", "vehicle_number": "KA01 TRIP 1",
    })
    database.start_session(SIMULATION_MODE, "Simulation", "normal", user_id=user["id"])
    session_id = 1
    for index in range(3):
        database.insert_reading({
            "session_id": session_id,
            "source_mode": SIMULATION_MODE,
            "vehicle_id": "KA01 TRIP 1",
            "engine_temperature_c": 90 + index,
            "battery_voltage_v": 13.5,
        })
    database.stop_session(session_id)

    trip_id = database.create_trip_summary(
        session_id, user["id"], vehicle_id, "KA01 TRIP 1"
    )
    assert trip_id is not None
    trips = database.get_trips(user["id"])
    assert len(trips) == 1
    assert trips.iloc[0]["readings_count"] == 3
    assert database.create_trip_summary(
        session_id, user["id"], vehicle_id, "KA01 TRIP 1"
    ) == trip_id
    assert len(database.get_trips_for_admin()) == 1


def test_trip_saving_is_per_user_and_sessions_are_scoped():
    first = auth.register("First Driver", "first@example.com", "car12345", "car12345")
    second = auth.register("Second Driver", "second@example.com", "car12345", "car12345")

    # Legacy sessions have no owner and stay visible so old trips can be saved.
    legacy_session = database.start_session(SIMULATION_MODE, "Simulation", "normal")
    for index in range(2):
        database.insert_reading({
            "session_id": legacy_session,
            "source_mode": SIMULATION_MODE,
            "vehicle_id": "DEMO",
            "engine_temperature_c": 90 + index,
        })
    database.stop_session(legacy_session)

    first_trip = database.create_trip_summary(legacy_session, first["id"], None, None)
    second_trip = database.create_trip_summary(legacy_session, second["id"], None, None)
    assert first_trip is not None
    assert second_trip is not None
    assert second_trip != first_trip
    assert len(database.get_trips(first["id"])) == 1
    assert len(database.get_trips(second["id"])) == 1

    # New sessions are private to the user who started them.
    private_session = database.start_session(
        SIMULATION_MODE, "Simulation", "normal", user_id=first["id"]
    )
    assert legacy_session in database.get_sessions(user_id=second["id"])["id"].tolist()
    assert private_session not in database.get_sessions(user_id=second["id"])["id"].tolist()
    assert database.create_trip_summary(
        private_session, second["id"], None, None
    ) is None
