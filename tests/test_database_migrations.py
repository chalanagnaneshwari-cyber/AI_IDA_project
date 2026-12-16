"""Regression tests for the SQLite schema migrations."""

from __future__ import annotations

import sqlite3

from modules import database


_USERS_SQL = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
)
"""

_OLD_VEHICLES_SQL = """
CREATE TABLE vehicles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    brand TEXT NOT NULL,
    model TEXT,
    vehicle_number TEXT,
    manufacture_year INTEGER,
    fuel_type TEXT,
    transmission TEXT,
    color TEXT,
    mileage_km INTEGER,
    engine_number TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT,
    UNIQUE(user_id),
    FOREIGN KEY(user_id) REFERENCES users(id)
)
"""

_NEW_VEHICLES_SQL = """
CREATE TABLE vehicles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    brand TEXT NOT NULL,
    model TEXT,
    vehicle_number TEXT,
    manufacture_year INTEGER,
    fuel_type TEXT,
    transmission TEXT,
    color TEXT,
    mileage_km INTEGER,
    engine_number TEXT,
    is_active INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id)
)
"""


def _maintenance_sql(reference: str) -> str:
    return f"""
    CREATE TABLE service_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        vehicle_id INTEGER NOT NULL,
        service_date TEXT NOT NULL,
        service_type TEXT NOT NULL,
        odometer_km INTEGER,
        cost REAL,
        next_due_date TEXT,
        next_due_km INTEGER,
        notes TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(vehicle_id) REFERENCES {reference}(id)
    );
    CREATE TABLE fuel_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        vehicle_id INTEGER NOT NULL,
        fill_date TEXT NOT NULL,
        odometer_km INTEGER,
        litres REAL,
        amount REAL,
        fuel_type TEXT,
        station TEXT,
        notes TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(vehicle_id) REFERENCES {reference}(id)
    );
    """


def _table_sql(path: str, table: str) -> str:
    connection = sqlite3.connect(path)
    try:
        row = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        return row[0] if row else ""
    finally:
        connection.close()


def _seed(connection: sqlite3.Connection, vehicles_sql: str) -> None:
    connection.execute(
        "INSERT INTO users (name, email, username, password_hash, created_at) "
        "VALUES ('Test User', 'test@example.com', 'testuser', 'hash', "
        "'2026-01-01 00:00:00')"
    )
    connection.execute(
        "INSERT INTO vehicles (id, user_id, brand, created_at, updated_at) "
        "VALUES (1, 1, 'Toyota', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
        if "is_active" not in vehicles_sql
        else "INSERT INTO vehicles (id, user_id, brand, is_active, created_at, updated_at) "
        "VALUES (1, 1, 'Toyota', 1, '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
    )
    connection.commit()


def test_vehicle_migration_keeps_maintenance_foreign_keys(tmp_path, monkeypatch):
    """A first-time migration must not repoint FKs at vehicles_old."""
    path = str(tmp_path / "legacy.db")
    connection = sqlite3.connect(path)
    connection.executescript(
        _USERS_SQL + ";" + _OLD_VEHICLES_SQL + ";" + _maintenance_sql("vehicles")
    )
    _seed(connection, _OLD_VEHICLES_SQL)
    connection.close()

    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()

    vehicles = database.get_vehicles(1)
    assert len(vehicles) == 1
    assert vehicles[0]["is_active"] == 1

    for table in ("service_log", "fuel_log"):
        sql = _table_sql(path, table).lower()
        assert "vehicles_old" not in sql
        assert "references vehicles(id)" in sql

    service_id = database.add_service(
        1, 1, {"service_date": "2026-01-05", "service_type": "Oil change", "cost": 45.0}
    )
    fuel_id = database.add_fuel(
        1, 1, {"fill_date": "2026-01-05", "litres": 20.0, "amount": 60.0}
    )
    assert service_id > 0
    assert fuel_id > 0


def test_repairs_existing_vehicles_old_foreign_keys(tmp_path, monkeypatch):
    """An already-migrated database with dangling FKs is repaired on init."""
    path = str(tmp_path / "broken.db")
    connection = sqlite3.connect(path)
    connection.executescript(
        _USERS_SQL + ";" + _NEW_VEHICLES_SQL + ";" + _maintenance_sql("vehicles_old")
    )
    _seed(connection, _NEW_VEHICLES_SQL)
    connection.close()

    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()

    for table in ("service_log", "fuel_log"):
        sql = _table_sql(path, table).lower()
        assert "vehicles_old" not in sql
        assert "references vehicles(id)" in sql

    check = sqlite3.connect(path)
    try:
        check.execute("PRAGMA foreign_keys=ON")
        assert check.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        check.close()

    assert database.add_fuel(1, 1, {"fill_date": "2026-01-06", "litres": 15.0}) > 0
