"""SQLite persistence for readings, predictions, diagnoses, sessions and alerts.

Every operation opens its own short-lived connection, which is safe with
Streamlit's repeated script runs and with the monitoring refresh loop.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Iterable

import pandas as pd
import streamlit as st

from .config import DB_PATH, DATA_DIR, SIMULATION_MODE, VEHICLE_ID, now_str

_ACTIVE_ALERT_COOLDOWN_SECONDS = 120


def _connect() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


SCHEMA = """
CREATE TABLE IF NOT EXISTS monitoring_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    started_at TEXT NOT NULL,
    stopped_at TEXT,
    mode TEXT NOT NULL,
    source TEXT NOT NULL,
    status TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS sensor_readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER,
    timestamp TEXT NOT NULL,
    source_mode TEXT NOT NULL,
    vehicle_id TEXT NOT NULL,
    engine_temperature_c REAL,
    engine_rpm REAL,
    battery_voltage_v REAL,
    oil_pressure REAL,
    fuel_level_pct REAL,
    vehicle_speed_kmh REAL,
    coolant_temperature_c REAL,
    vibration_level REAL,
    coolant_level TEXT,
    tire_pressure_psi REAL,
    brake_temperature_c REAL,
    ev_battery_health_pct REAL,
    motor_temperature_c REAL,
    engine_load_pct REAL,
    FOREIGN KEY(session_id) REFERENCES monitoring_sessions(id)
);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    source_mode TEXT NOT NULL,
    vehicle_id TEXT,
    engine_temperature_c REAL,
    engine_rpm REAL,
    battery_voltage_v REAL,
    oil_pressure REAL,
    fuel_level_pct REAL,
    vehicle_speed_kmh REAL,
    coolant_temperature_c REAL,
    vibration_level REAL,
    tire_pressure_psi REAL,
    brake_temperature_c REAL,
    ev_battery_health_pct REAL,
    motor_temperature_c REAL,
    engine_load_pct REAL,
    model_fault TEXT,
    model_confidence REAL,
    breakdown_probability REAL,
    primary_fault TEXT,
    risk_level TEXT,
    confidence REAL,
    symptoms TEXT,
    causes TEXT,
    actions TEXT,
    rules TEXT,
    explanation TEXT
);

CREATE TABLE IF NOT EXISTS diagnoses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    source TEXT NOT NULL,
    symptoms TEXT NOT NULL,
    primary_fault TEXT,
    risk_level TEXT,
    confidence REAL,
    result TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    severity TEXT NOT NULL,
    alert_key TEXT NOT NULL,
    sensor TEXT NOT NULL,
    message TEXT NOT NULL,
    value TEXT,
    acknowledged INTEGER NOT NULL DEFAULT 0,
    acknowledged_at TEXT,
    occurrences INTEGER NOT NULL DEFAULT 1,
    source_mode TEXT NOT NULL,
    vehicle_id TEXT
);

-- Accounts. Passwords are stored as PBKDF2 hashes, never as plain text.
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL COLLATE NOCASE UNIQUE,
    username TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_login TEXT
);

-- Several vehicles per account; exactly one is active at a time.
CREATE TABLE IF NOT EXISTS vehicles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    brand TEXT NOT NULL,
    model TEXT,
    vehicle_number TEXT,
    vehicle_type TEXT,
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
);

CREATE TABLE IF NOT EXISTS password_resets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    requested_at TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id)
);

-- Maintenance and running-cost records, tied to one of the user's cars.
CREATE TABLE IF NOT EXISTS service_log (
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
    FOREIGN KEY(vehicle_id) REFERENCES vehicles(id)
);

CREATE TABLE IF NOT EXISTS fuel_log (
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
    FOREIGN KEY(vehicle_id) REFERENCES vehicles(id)
);

-- Delivery settings for real alerts (SMTP / Telegram / generic webhook).
CREATE TABLE IF NOT EXISTS notification_settings (
    user_id INTEGER PRIMARY KEY,
    min_severity TEXT NOT NULL DEFAULT 'CRITICAL',
    email_enabled INTEGER NOT NULL DEFAULT 0,
    email_to TEXT,
    smtp_host TEXT,
    smtp_port INTEGER NOT NULL DEFAULT 587,
    smtp_user TEXT,
    smtp_password TEXT,
    smtp_tls INTEGER NOT NULL DEFAULT 1,
    telegram_enabled INTEGER NOT NULL DEFAULT 0,
    telegram_token TEXT,
    telegram_chat_id TEXT,
    webhook_enabled INTEGER NOT NULL DEFAULT 0,
    webhook_url TEXT,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS notification_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    timestamp TEXT NOT NULL,
    channel TEXT NOT NULL,
    target TEXT,
    alert_key TEXT,
    severity TEXT,
    message TEXT,
    status TEXT NOT NULL,
    error TEXT,
    FOREIGN KEY(user_id) REFERENCES users(id)
);

-- Small key/value stores for one-time migrations and admin-only settings.
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

-- Successful sign-ins for every account (normal users and administrators).
CREATE TABLE IF NOT EXISTS login_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    username TEXT NOT NULL,
    email TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    login_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'app',
    status TEXT NOT NULL DEFAULT 'success',
    FOREIGN KEY(user_id) REFERENCES users(id)
);

-- One saved drive report per user per monitoring session.
CREATE TABLE IF NOT EXISTS trips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    vehicle_id INTEGER,
    vehicle_number TEXT,
    started_at TEXT NOT NULL,
    stopped_at TEXT NOT NULL,
    readings_count INTEGER NOT NULL,
    duration_minutes REAL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(session_id) REFERENCES monitoring_sessions(id),
    FOREIGN KEY(user_id) REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_readings_timestamp ON sensor_readings(timestamp);
CREATE INDEX IF NOT EXISTS idx_predictions_timestamp ON predictions(timestamp);
CREATE INDEX IF NOT EXISTS idx_alerts_active ON alerts(acknowledged, severity, last_seen);
CREATE INDEX IF NOT EXISTS idx_vehicles_user ON vehicles(user_id);
CREATE INDEX IF NOT EXISTS idx_service_vehicle ON service_log(vehicle_id, service_date);
CREATE INDEX IF NOT EXISTS idx_fuel_vehicle ON fuel_log(vehicle_id, fill_date);
CREATE INDEX IF NOT EXISTS idx_trips_user ON trips(user_id, started_at);
CREATE INDEX IF NOT EXISTS idx_trips_session_user ON trips(session_id, user_id);
CREATE INDEX IF NOT EXISTS idx_notification_log_user ON notification_log(user_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_login_history_user ON login_history(user_id, login_at);
"""


def _migrate_vehicles(connection: sqlite3.Connection) -> None:
    """Upgrade the original one-car-per-user table to multiple cars safely."""
    columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(vehicles)").fetchall()
    }
    if "is_active" in columns:
        return
    # Old tables had UNIQUE(user_id); rebuild without it. legacy_alter_table
    # keeps dependent foreign keys pointing at "vehicles" instead of
    # rewriting them to "vehicles_old" during the rename.
    connection.execute("PRAGMA legacy_alter_table=ON")
    try:
        connection.execute("ALTER TABLE vehicles RENAME TO vehicles_old")
        connection.execute(
            """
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
        )
        connection.execute(
            """
            INSERT INTO vehicles (
                id, user_id, brand, model, vehicle_number, manufacture_year,
                fuel_type, transmission, color, mileage_km, engine_number,
                is_active, created_at, updated_at
            )
            SELECT id, user_id, brand, model, vehicle_number, manufacture_year,
                   fuel_type, transmission, color, mileage_km, engine_number,
                   1, COALESCE(updated_at, '2026-01-01 00:00:00'),
                   COALESCE(updated_at, '2026-01-01 00:00:00')
            FROM vehicles_old
            """
        )
        connection.execute("DROP TABLE vehicles_old")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_vehicles_user ON vehicles(user_id)")
    finally:
        connection.execute("PRAGMA legacy_alter_table=OFF")


def _rebuild_table(connection: sqlite3.Connection, name: str, new_sql: str) -> None:
    """Rebuild a table with new DDL while preserving its rows and indexes."""
    old_name = f"{name}__old"
    if connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (old_name,)
    ).fetchone():
        connection.execute(f'DROP TABLE "{old_name}"')
    companions = connection.execute(
        "SELECT type, name, sql FROM sqlite_master "
        "WHERE tbl_name=? AND type IN ('index','trigger') AND sql IS NOT NULL",
        (name,),
    ).fetchall()
    connection.execute("PRAGMA legacy_alter_table=ON")
    try:
        connection.execute(f'ALTER TABLE "{name}" RENAME TO "{old_name}"')
        connection.execute(new_sql)
        old_columns = [
            r["name"] for r in connection.execute(f'PRAGMA table_info("{old_name}")')
        ]
        new_columns = {
            r["name"] for r in connection.execute(f'PRAGMA table_info("{name}")')
        }
        shared = [c for c in old_columns if c in new_columns]
        if shared:
            cols = ", ".join(f'"{c}"' for c in shared)
            connection.execute(
                f'INSERT INTO "{name}" ({cols}) SELECT {cols} FROM "{old_name}"'
            )
        connection.execute(f'DROP TABLE "{old_name}"')
    finally:
        connection.execute("PRAGMA legacy_alter_table=OFF")
    for companion in companions:
        connection.execute(companion["sql"])


def _repair_vehicle_foreign_keys(connection: sqlite3.Connection) -> None:
    """Repair databases where an older migration left FKs on vehicles_old."""
    tables = connection.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL"
    ).fetchall()
    for row in tables:
        name = row["name"]
        sql = row["sql"]
        if name == "vehicles_old" or "vehicles_old" not in sql.lower():
            continue
        repaired_sql = (
            sql.replace('"vehicles_old"', "vehicles")
            .replace("`vehicles_old`", "vehicles")
            .replace("[vehicles_old]", "vehicles")
            .replace("vehicles_old", "vehicles")
        )
        _rebuild_table(connection, name, repaired_sql)


_TRIPS_TABLE_SQL = """
CREATE TABLE trips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    vehicle_id INTEGER,
    vehicle_number TEXT,
    started_at TEXT NOT NULL,
    stopped_at TEXT NOT NULL,
    readings_count INTEGER NOT NULL,
    duration_minutes REAL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(session_id) REFERENCES monitoring_sessions(id),
    FOREIGN KEY(user_id) REFERENCES users(id)
)
"""


def _migrate_trip_schema(connection: sqlite3.Connection) -> None:
    """Allow one trip per user per session instead of one trip globally."""
    unique_on_session = False
    for index in connection.execute("PRAGMA index_list(trips)").fetchall():
        if not index["unique"]:
            continue
        index_name = index["name"]
        columns = [
            row["name"]
            for row in connection.execute(f'PRAGMA index_info("{index_name}")').fetchall()
        ]
        if columns == ["session_id"]:
            unique_on_session = True
            break
    if unique_on_session:
        _rebuild_table(connection, "trips", _TRIPS_TABLE_SQL)
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_trips_session_user ON trips(session_id, user_id)"
    )


def _ensure_columns(connection: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
    """Add missing columns for backward-compatible schema upgrades."""
    existing = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}
    for name, ddl in columns.items():
        if name not in existing:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def _migrate_sensor_schema(connection: sqlite3.Connection) -> None:
    _ensure_columns(connection, "vehicles", {"vehicle_type": "TEXT"})
    sensor_cols = {
        "tire_pressure_psi": "REAL",
        "brake_temperature_c": "REAL",
        "ev_battery_health_pct": "REAL",
        "motor_temperature_c": "REAL",
        "engine_load_pct": "REAL",
    }
    _ensure_columns(connection, "sensor_readings", sensor_cols)
    _ensure_columns(connection, "predictions", sensor_cols)
    _ensure_columns(connection, "alerts", {"vehicle_id": "TEXT"})
    _ensure_columns(connection, "users", {"profile_picture": "TEXT", "theme_pref": "TEXT", "units_pref": "TEXT"})


def _migrate_session_schema(connection: sqlite3.Connection) -> None:
    """Add session ownership so users only see/create trips for their sessions."""
    _ensure_columns(connection, "monitoring_sessions", {"user_id": "INTEGER"})
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_sessions_user ON monitoring_sessions(user_id)"
    )


def _migrate_users(connection: sqlite3.Connection) -> None:
    """Ensure the admin flag exists and at least one account holds it."""
    columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(users)").fetchall()
    }
    if "is_admin" not in columns:
        connection.execute(
            "ALTER TABLE users ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0"
        )
    if connection.execute("SELECT 1 FROM users WHERE is_admin = 1 LIMIT 1").fetchone() is None:
        first = connection.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()
        if first is not None:
            connection.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (first[0],))


def _migrate_login_history(connection: sqlite3.Connection) -> None:
    """Backfill existing last-login timestamps once, then remember it was done."""
    if connection.execute(
        "SELECT 1 FROM schema_meta WHERE key = 'login_history_backfilled'"
    ).fetchone():
        return
    _ensure_columns(connection, "users", {"last_login": "TEXT"})
    connection.execute(
        """
        INSERT INTO login_history
            (user_id, username, email, role, login_at, source, status)
        SELECT u.id, u.username, u.email,
               CASE WHEN u.is_admin = 1 THEN 'admin' ELSE 'user' END,
               u.last_login, 'backfill', 'success'
        FROM users u
        WHERE u.last_login IS NOT NULL
        """
    )
    connection.execute(
        "INSERT INTO schema_meta (key, value) VALUES ('login_history_backfilled', ?)",
        (now_str(),),
    )


def _migrate_smtp_credentials(connection: sqlite3.Connection) -> None:
    """Move sender credentials out of user rows into admin-only settings, once."""
    if connection.execute(
        "SELECT 1 FROM schema_meta WHERE key = 'smtp_credentials_migrated'"
    ).fetchone():
        return
    row = connection.execute(
        "SELECT smtp_host, smtp_port, smtp_user, smtp_password, smtp_tls "
        "FROM notification_settings "
        "WHERE COALESCE(smtp_host, '') <> '' OR COALESCE(smtp_user, '') <> '' "
        "   OR COALESCE(smtp_password, '') <> '' "
        "ORDER BY user_id LIMIT 1"
    ).fetchone()
    if row is not None:
        for key, value in {
            "smtp_host": row["smtp_host"],
            "smtp_port": row["smtp_port"],
            "smtp_user": row["smtp_user"],
            "smtp_password": row["smtp_password"],
            "smtp_tls": row["smtp_tls"],
        }.items():
            if value not in (None, ""):
                connection.execute(
                    "INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)",
                    (key, str(value)),
                )
        connection.execute(
            "UPDATE notification_settings "
            "SET smtp_host = '', smtp_user = '', smtp_password = ''"
        )
    connection.execute(
        "INSERT INTO schema_meta (key, value) VALUES ('smtp_credentials_migrated', ?)",
        (now_str(),),
    )


def init_db() -> None:
    """Create the database and tables if they do not exist yet."""
    with _connect() as connection:
        connection.executescript(SCHEMA)
        # executescript() commits pending work, so the FK pragma can be
        # toggled here. Table rebuilds need it off, then we restore it.
        connection.execute("PRAGMA foreign_keys=OFF")
        try:
            _migrate_vehicles(connection)
            _repair_vehicle_foreign_keys(connection)
            _migrate_session_schema(connection)
            _migrate_trip_schema(connection)
            _migrate_users(connection)
            _migrate_sensor_schema(connection)
            _migrate_login_history(connection)
            _migrate_smtp_credentials(connection)
        finally:
            connection.execute("PRAGMA foreign_keys=ON")


def _insert(table: str, payload: dict[str, Any]) -> int:
    """Insert known columns only, so extra UI/session fields cannot break storage."""
    with _connect() as connection:
        known = {
            row["name"]
            for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
        }
        clean = {key: value for key, value in payload.items() if key in known}
        if not clean:
            raise ValueError(f"No valid columns supplied for table {table}")
        columns = ", ".join(clean.keys())
        placeholders = ", ".join("?" for _ in clean)
        cursor = connection.execute(
            f"INSERT INTO {table} ({columns}) VALUES ({placeholders})",
            tuple(clean.values()),
        )
        return int(cursor.lastrowid)


def query_df(sql: str, params: Iterable[Any] = ()) -> pd.DataFrame:
    """Run a SELECT statement and return the result as a DataFrame."""
    init_db()
    with _connect() as connection:
        return pd.read_sql_query(sql, connection, params=tuple(params))


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------

def start_session(mode: str, source: str, notes: str = "",
                  user_id: int | None = None) -> int:
    return _insert(
        "monitoring_sessions",
        {
            "user_id": user_id,
            "started_at": now_str(),
            "stopped_at": None,
            "mode": mode,
            "source": source,
            "status": "RUNNING",
            "notes": notes,
        },
    )


def stop_session(session_id: int) -> None:
    with _connect() as connection:
        connection.execute(
            "UPDATE monitoring_sessions SET status = 'STOPPED', stopped_at = ? "
            "WHERE id = ?",
            (now_str(), session_id),
        )


def get_sessions(limit: int = 100, user_id: int | None = None) -> pd.DataFrame:
    """List sessions, optionally scoped to one user.

    Legacy rows created before session ownership existed have a NULL user_id;
    those stay visible so old sessions can still be turned into trip reports.
    """
    if user_id is None:
        return query_df(
            "SELECT * FROM monitoring_sessions ORDER BY id DESC LIMIT ?", (limit,)
        )
    return query_df(
        "SELECT * FROM monitoring_sessions WHERE user_id = ? OR user_id IS NULL "
        "ORDER BY id DESC LIMIT ?",
        (user_id, limit),
    )


# ---------------------------------------------------------------------------
# Sensor readings
# ---------------------------------------------------------------------------

def insert_reading(reading: dict[str, Any]) -> int:
    """Persist one reading. Unknown keys are ignored."""
    allowed = [
        "session_id", "timestamp", "source_mode", "vehicle_id",
        "engine_temperature_c", "engine_rpm", "battery_voltage_v",
        "oil_pressure", "fuel_level_pct", "vehicle_speed_kmh",
        "coolant_temperature_c", "vibration_level", "coolant_level",
        "tire_pressure_psi", "brake_temperature_c", "ev_battery_health_pct",
        "motor_temperature_c", "engine_load_pct",
    ]
    payload = {key: reading.get(key) for key in allowed}
    payload["timestamp"] = payload.get("timestamp") or now_str()
    payload["source_mode"] = payload.get("source_mode") or SIMULATION_MODE
    payload["vehicle_id"] = payload.get("vehicle_id") or VEHICLE_ID
    return _insert("sensor_readings", payload)


def get_readings(
    limit: int = 500,
    start: str | None = None,
    end: str | None = None,
    session_id: int | None = None,
    vehicle_id: str | None = None,
) -> pd.DataFrame:
    clauses: list[str] = []
    params: list[Any] = []
    if start:
        clauses.append("timestamp >= ?")
        params.append(start)
    if end:
        clauses.append("timestamp <= ?")
        params.append(end)
    if session_id is not None:
        clauses.append("session_id = ?")
        params.append(session_id)
    if vehicle_id:
        clauses.append("vehicle_id = ?")
        params.append(vehicle_id)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    return query_df(
        f"SELECT * FROM sensor_readings {where} ORDER BY timestamp DESC, id DESC LIMIT ?",
        params,
    )


# ---------------------------------------------------------------------------
# Predictions and manual diagnoses
# ---------------------------------------------------------------------------

def insert_prediction(record: dict[str, Any]) -> int:
    payload = dict(record)
    for list_field in ("symptoms", "causes", "actions", "rules"):
        value = payload.get(list_field)
        if value is not None and not isinstance(value, str):
            payload[list_field] = json.dumps(value, ensure_ascii=False)
    if payload.get("timestamp") is None:
        payload["timestamp"] = now_str()
    return _insert("predictions", payload)


def get_predictions(limit: int = 200, vehicle_id: str | None = None) -> pd.DataFrame:
    if vehicle_id:
        return query_df(
            "SELECT * FROM predictions WHERE vehicle_id = ? ORDER BY timestamp DESC, id DESC LIMIT ?",
            (vehicle_id, limit),
        )
    return query_df(
        "SELECT * FROM predictions ORDER BY timestamp DESC, id DESC LIMIT ?", (limit,)
    )


def insert_diagnosis(record: dict[str, Any]) -> int:
    payload = dict(record)
    payload.setdefault("timestamp", now_str())
    if not isinstance(payload.get("result"), str):
        payload["result"] = json.dumps(payload.get("result", {}), ensure_ascii=False)
    return _insert("diagnoses", payload)


def get_diagnoses(limit: int = 200) -> pd.DataFrame:
    return query_df(
        "SELECT * FROM diagnoses ORDER BY timestamp DESC, id DESC LIMIT ?", (limit,)
    )


# ---------------------------------------------------------------------------
# Alerts with de-duplication and acknowledgement
# ---------------------------------------------------------------------------

def create_alert(
    severity: str,
    alert_key: str,
    sensor: str,
    message: str,
    value: str = "",
    source_mode: str = "SIMULATION",
    cooldown_seconds: int = _ACTIVE_ALERT_COOLDOWN_SECONDS,
    vehicle_id: str | None = None,
) -> tuple[int | None, bool]:
    """Create or refresh an active alert.

    Identical unacknowledged alerts inside the cooldown window are folded into
    the existing record by incrementing ``occurrences``. Returns
    ``(alert_id, created_new)``.
    """
    init_db()
    timestamp = now_str()
    cutoff = (
        datetime.now() - timedelta(seconds=cooldown_seconds)
    ).replace(microsecond=0).isoformat(sep=" ")
    with _connect() as connection:
        existing = connection.execute(
            "SELECT id FROM alerts WHERE alert_key = ? AND acknowledged = 0 "
            "AND last_seen >= ? AND (vehicle_id = ? OR (? IS NULL AND vehicle_id IS NULL)) ORDER BY id DESC LIMIT 1",
            (alert_key, cutoff, vehicle_id, vehicle_id),
        ).fetchone()
        if existing is not None:
            connection.execute(
                "UPDATE alerts SET occurrences = occurrences + 1, last_seen = ?, "
                "message = ?, value = ?, vehicle_id = COALESCE(vehicle_id, ?) WHERE id = ?",
                (timestamp, message, value, vehicle_id, existing[0]),
            )
            return int(existing[0]), False
        cursor = connection.execute(
            "INSERT INTO alerts (timestamp, last_seen, severity, alert_key, sensor, "
            "message, value, acknowledged, occurrences, source_mode, vehicle_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 0, 1, ?, ?)",
            (timestamp, timestamp, severity, alert_key, sensor, message, value, source_mode, vehicle_id),
        )
        return int(cursor.lastrowid), True


def get_active_alerts(vehicle_id: str | None = None) -> pd.DataFrame:
    if vehicle_id:
        return query_df(
            "SELECT * FROM alerts WHERE acknowledged = 0 AND vehicle_id = ? "
            "ORDER BY CASE severity WHEN 'EMERGENCY' THEN 0 WHEN 'CRITICAL' THEN 1 WHEN 'WARNING' THEN 2 ELSE 3 END, "
            "last_seen DESC, id DESC",
            (vehicle_id,),
        )
    return query_df(
        "SELECT * FROM alerts WHERE acknowledged = 0 "
        "ORDER BY CASE severity WHEN 'EMERGENCY' THEN 0 WHEN 'CRITICAL' THEN 1 WHEN 'WARNING' THEN 2 ELSE 3 END, "
        "last_seen DESC, id DESC"
    )


def get_alerts(limit: int = 300, vehicle_id: str | None = None) -> pd.DataFrame:
    if vehicle_id:
        return query_df(
            "SELECT * FROM alerts WHERE vehicle_id = ? ORDER BY timestamp DESC, id DESC LIMIT ?",
            (vehicle_id, limit),
        )
    return query_df(
        "SELECT * FROM alerts ORDER BY timestamp DESC, id DESC LIMIT ?", (limit,)
    )


def acknowledge_alert(alert_id: int) -> None:
    with _connect() as connection:
        connection.execute(
            "UPDATE alerts SET acknowledged = 1, acknowledged_at = ? WHERE id = ?",
            (now_str(), alert_id),
        )


def acknowledge_all_alerts() -> int:
    with _connect() as connection:
        cursor = connection.execute(
            "UPDATE alerts SET acknowledged = 1, acknowledged_at = ? "
            "WHERE acknowledged = 0",
            (now_str(),),
        )
        return int(cursor.rowcount)


# ---------------------------------------------------------------------------
# Accounts and vehicle profiles
# ---------------------------------------------------------------------------


def create_user(name: str, email: str, username: str, password_hash: str) -> int:
    """Create an account and grant admin only to the configured admin email."""
    init_db()

    configured_admin_email = ""
    try:
        configured_admin_email = str(st.secrets.get("ADMIN_EMAIL", "")).strip().lower()
    except Exception:
        configured_admin_email = ""

    is_admin = int(
        bool(configured_admin_email)
        and email.strip().lower() == configured_admin_email
    )

    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO users
            (name, email, username, password_hash, is_admin, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                name.strip(),
                email.strip().lower(),
                username.strip(),
                password_hash,
                is_admin,
                now_str(),
            ),
        )
        return int(cursor.lastrowid)


def get_user_by_email(email: str) -> sqlite3.Row | None:
    init_db()
    with _connect() as connection:
        return connection.execute(
            "SELECT * FROM users WHERE email = ? COLLATE NOCASE", (email.strip(),)
        ).fetchone()


def get_user_by_username(username: str) -> sqlite3.Row | None:
    init_db()
    with _connect() as connection:
        return connection.execute(
            "SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username.strip(),)
        ).fetchone()


def get_user(user_id: int) -> sqlite3.Row | None:
    init_db()
    with _connect() as connection:
        return connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def update_password(user_id: int, password_hash: str) -> None:
    timestamp = now_str()
    with _connect() as connection:
        connection.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id)
        )
        connection.execute(
            "INSERT INTO password_resets (user_id, requested_at, completed_at) VALUES (?, ?, ?)",
            (user_id, timestamp, timestamp),
        )


def record_login(user_id: int, source: str = "app", status: str = "success") -> None:
    """Update last_login and append one row to the admin-visible login history."""
    init_db()
    timestamp = now_str()
    with _connect() as connection:
        connection.execute(
            "UPDATE users SET last_login = ? WHERE id = ?", (timestamp, user_id)
        )
        row = connection.execute(
            "SELECT username, email, is_admin FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if row is None:
            return
        connection.execute(
            "INSERT INTO login_history "
            "(user_id, username, email, role, login_at, source, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                user_id, row["username"], row["email"],
                "admin" if row["is_admin"] else "user",
                timestamp, str(source or "app")[:40], str(status or "success")[:40],
            ),
        )


def get_login_history(limit: int = 500, user_id: int | None = None) -> pd.DataFrame:
    """List sign-ins newest first, optionally scoped to one account."""
    init_db()
    columns = "id, user_id, username, email, role, login_at, source, status"
    if user_id is None:
        return query_df(
            f"SELECT {columns} FROM login_history ORDER BY id DESC LIMIT ?", (limit,)
        )
    return query_df(
        f"SELECT {columns} FROM login_history WHERE user_id = ? "
        "ORDER BY id DESC LIMIT ?",
        (user_id, limit),
    )


def delete_login_entry(entry_id: int) -> None:
    """Remove one login-history row (admin action)."""
    with _connect() as connection:
        connection.execute("DELETE FROM login_history WHERE id = ?", (int(entry_id),))


def clear_login_history() -> int:
    """Remove every login-history row (admin action). Returns the row count."""
    with _connect() as connection:
        cursor = connection.execute("DELETE FROM login_history")
        return int(cursor.rowcount)


def update_user_profile(user_id: int, *, name: str, email: str) -> None:
    with _connect() as connection:
        connection.execute(
            "UPDATE users SET name = ?, email = ? WHERE id = ?",
            (name.strip(), email.strip().lower(), user_id),
        )


def update_user_preferences(user_id: int, **prefs: Any) -> None:
    allowed = {"profile_picture", "theme_pref", "units_pref"}
    clean = {k: v for k, v in prefs.items() if k in allowed}
    if not clean:
        return
    assignments = ", ".join(f"{k} = ?" for k in clean)
    params = list(clean.values()) + [user_id]
    with _connect() as connection:
        connection.execute(f"UPDATE users SET {assignments} WHERE id = ?", params)


def get_all_vehicles(limit: int = 500) -> pd.DataFrame:
    return query_df(
        "SELECT v.*, u.name AS owner_name, u.email AS owner_email "
        "FROM vehicles v JOIN users u ON u.id = v.user_id "
        "ORDER BY v.updated_at DESC, v.id DESC LIMIT ?", (limit,)
    )


def get_alerts_summary() -> pd.DataFrame:
    return query_df(
        "SELECT severity, COUNT(*) as count FROM alerts WHERE acknowledged = 0 GROUP BY severity"
    )


VEHICLE_FIELDS = [
    "brand", "model", "vehicle_number", "vehicle_type", "manufacture_year", "fuel_type",
    "transmission", "color", "mileage_km", "engine_number",
]


def _vehicle_values(details: dict[str, Any]) -> dict[str, Any]:
    clean = {field: details.get(field) for field in VEHICLE_FIELDS}
    clean["brand"] = str(clean.get("brand") or "").strip()
    if not clean["brand"]:
        raise ValueError("Car brand is required.")
    return clean


def add_vehicle(user_id: int, details: dict[str, Any]) -> int:
    """Add a car to the user's garage; the first one becomes active."""
    init_db()
    clean = _vehicle_values(details)
    timestamp = now_str()
    with _connect() as connection:
        has_vehicle = connection.execute(
            "SELECT 1 FROM vehicles WHERE user_id = ? LIMIT 1", (user_id,)
        ).fetchone() is not None
        cursor = connection.execute(
            "INSERT INTO vehicles (user_id, brand, model, vehicle_number, vehicle_type, "
            "manufacture_year, fuel_type, transmission, color, mileage_km, "
            "engine_number, is_active, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id, clean["brand"], clean["model"], clean["vehicle_number"], clean.get("vehicle_type"),
                clean["manufacture_year"], clean["fuel_type"], clean["transmission"],
                clean["color"], clean["mileage_km"], clean["engine_number"],
                0 if has_vehicle else 1, timestamp, timestamp,
            ),
        )
        return int(cursor.lastrowid)


def update_vehicle(user_id: int, vehicle_id: int, details: dict[str, Any]) -> None:
    clean = _vehicle_values(details)
    with _connect() as connection:
        assignments = ", ".join(f"{field} = ?" for field in VEHICLE_FIELDS)
        connection.execute(
            f"UPDATE vehicles SET {assignments}, updated_at = ? "
            "WHERE id = ? AND user_id = ?",
            (*(clean[field] for field in VEHICLE_FIELDS), now_str(), vehicle_id, user_id),
        )


def get_vehicles(user_id: int) -> list[sqlite3.Row]:
    init_db()
    with _connect() as connection:
        return connection.execute(
            "SELECT * FROM vehicles WHERE user_id = ? ORDER BY is_active DESC, id DESC",
            (user_id,),
        ).fetchall()


def get_vehicle(vehicle_id: int, user_id: int | None = None) -> sqlite3.Row | None:
    init_db()
    with _connect() as connection:
        if user_id is None:
            return connection.execute(
                "SELECT * FROM vehicles WHERE id = ?", (vehicle_id,)
            ).fetchone()
        return connection.execute(
            "SELECT * FROM vehicles WHERE id = ? AND user_id = ?", (vehicle_id, user_id)
        ).fetchone()


def get_active_vehicle(user_id: int) -> sqlite3.Row | None:
    init_db()
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM vehicles WHERE user_id = ? AND is_active = 1 LIMIT 1", (user_id,)
        ).fetchone()
        if row is not None:
            return row
        row = connection.execute(
            "SELECT * FROM vehicles WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user_id,)
        ).fetchone()
    if row is not None:
        set_active_vehicle(user_id, int(row["id"]))
    return row


def set_active_vehicle(user_id: int, vehicle_id: int) -> None:
    init_db()
    with _connect() as connection:
        owned = connection.execute(
            "SELECT 1 FROM vehicles WHERE id = ? AND user_id = ?", (vehicle_id, user_id)
        ).fetchone()
        if owned is None:
            raise ValueError("That vehicle does not belong to this account.")
        connection.execute("UPDATE vehicles SET is_active = 0 WHERE user_id = ?", (user_id,))
        connection.execute("UPDATE vehicles SET is_active = 1 WHERE id = ?", (vehicle_id,))


def delete_vehicle(user_id: int, vehicle_id: int) -> None:
    with _connect() as connection:
        was_active = connection.execute(
            "SELECT is_active FROM vehicles WHERE id = ? AND user_id = ?",
            (vehicle_id, user_id),
        ).fetchone()
        if was_active is None:
            return
        connection.execute("DELETE FROM vehicles WHERE id = ?", (vehicle_id,))
        if was_active["is_active"]:
            next_vehicle = connection.execute(
                "SELECT id FROM vehicles WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user_id,)
            ).fetchone()
            if next_vehicle is not None:
                connection.execute("UPDATE vehicles SET is_active = 1 WHERE id = ?", (next_vehicle[0],))


def relabel_vehicle(old_number: str, new_number: str) -> int:
    """Retag existing records when the user changes or first saves a car number."""
    old = str(old_number or "").strip()
    new = str(new_number or "").strip()
    if not old or not new or old == new:
        return 0
    total = 0
    with _connect() as connection:
        for table in ("sensor_readings", "predictions"):
            cursor = connection.execute(
                f"UPDATE {table} SET vehicle_id = ? WHERE vehicle_id = ?", (new, old)
            )
            total += int(cursor.rowcount)
    return total


def relabel_demo_vehicle(vehicle_number: str) -> int:
    """Replace the demo tag on existing records with the user's car number."""
    return relabel_vehicle(VEHICLE_ID, vehicle_number)


# ---------------------------------------------------------------------------
# Maintenance, fuel, notifications and trip reports
# ---------------------------------------------------------------------------

SERVICE_FIELDS = [
    "service_date", "service_type", "odometer_km", "cost",
    "next_due_date", "next_due_km", "notes",
]
FUEL_FIELDS = [
    "fill_date", "odometer_km", "litres", "amount", "fuel_type", "station", "notes",
]


# ---------------------------------------------------------------------------
# Maintenance, fuel, notifications and trip reports
# ---------------------------------------------------------------------------

SERVICE_FIELDS = [
    "service_date", "service_type", "odometer_km", "cost",
    "next_due_date", "next_due_km", "notes",
]
FUEL_FIELDS = [
    "fill_date", "odometer_km", "litres", "amount", "fuel_type", "station", "notes",
]


def _record(table: str, user_id: int, vehicle_id: int, fields: list[str],
            values: dict[str, Any]) -> int:
    init_db()
    clean = {field: values.get(field) for field in fields}
    clean["user_id"] = user_id
    clean["vehicle_id"] = vehicle_id
    clean["created_at"] = now_str()
    return _insert(table, clean)


def add_service(user_id: int, vehicle_id: int, values: dict[str, Any]) -> int:
    return _record("service_log", user_id, vehicle_id, SERVICE_FIELDS, values)


def get_services(user_id: int, vehicle_id: int | None = None,
                 limit: int = 200) -> pd.DataFrame:
    where = "user_id = ?"
    params: list[Any] = [user_id]
    if vehicle_id is not None:
        where += " AND vehicle_id = ?"
        params.append(vehicle_id)
    params.append(limit)
    return query_df(
        f"SELECT * FROM service_log WHERE {where} ORDER BY service_date DESC, id DESC LIMIT ?",
        params,
    )


def delete_service(user_id: int, service_id: int) -> None:
    with _connect() as connection:
        connection.execute(
            "DELETE FROM service_log WHERE id = ? AND user_id = ?", (service_id, user_id)
        )


def add_fuel(user_id: int, vehicle_id: int, values: dict[str, Any]) -> int:
    return _record("fuel_log", user_id, vehicle_id, FUEL_FIELDS, values)


def get_fuel_log(user_id: int, vehicle_id: int | None = None,
                 limit: int = 300) -> pd.DataFrame:
    where = "user_id = ?"
    params: list[Any] = [user_id]
    if vehicle_id is not None:
        where += " AND vehicle_id = ?"
        params.append(vehicle_id)
    params.append(limit)
    return query_df(
        f"SELECT * FROM fuel_log WHERE {where} ORDER BY fill_date DESC, id DESC LIMIT ?",
        params,
    )


def delete_fuel(user_id: int, fuel_id: int) -> None:
    with _connect() as connection:
        connection.execute(
            "DELETE FROM fuel_log WHERE id = ? AND user_id = ?", (fuel_id, user_id)
        )


NOTIFICATION_DEFAULTS = {
    "min_severity": "CRITICAL",
    "email_enabled": 0, "email_to": "", "smtp_host": "", "smtp_port": 587,
    "smtp_user": "", "smtp_password": "", "smtp_tls": 1,
    "telegram_enabled": 0, "telegram_token": "", "telegram_chat_id": "",
    "webhook_enabled": 0, "webhook_url": "",
}

# SMTP sender credentials are admin-only; users own every other field.
SMTP_SETTING_DEFAULTS = {
    "smtp_host": "", "smtp_port": 587,
    "smtp_user": "", "smtp_password": "", "smtp_tls": 1,
}
USER_NOTIFICATION_KEYS = {
    key for key in NOTIFICATION_DEFAULTS if key not in SMTP_SETTING_DEFAULTS
}


def get_app_settings() -> dict[str, Any]:
    """Return admin-controlled application settings (currently SMTP delivery)."""
    init_db()
    settings = dict(SMTP_SETTING_DEFAULTS)
    with _connect() as connection:
        for row in connection.execute("SELECT key, value FROM app_settings"):
            if row["key"] in settings:
                settings[row["key"]] = row["value"]
    settings["smtp_port"] = int(settings["smtp_port"] or 587)
    settings["smtp_tls"] = int(bool(int(settings["smtp_tls"] or 0)))
    return settings


def save_app_settings(values: dict[str, Any]) -> None:
    """Persist admin-only settings; unknown keys are ignored."""
    init_db()
    clean = {key: values.get(key, SMTP_SETTING_DEFAULTS[key])
             for key in SMTP_SETTING_DEFAULTS}
    clean["smtp_port"] = int(clean["smtp_port"] or 587)
    clean["smtp_tls"] = int(bool(clean["smtp_tls"]))
    with _connect() as connection:
        connection.executemany(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            [(key, str(value)) for key, value in clean.items()],
        )


def get_notification_settings(user_id: int) -> dict[str, Any]:
    """Merge admin SMTP config with the per-user delivery preferences."""
    settings = dict(NOTIFICATION_DEFAULTS)
    settings.update(get_app_settings())
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM notification_settings WHERE user_id = ?", (user_id,)
        ).fetchone()
    if row is not None:
        settings.update({key: row[key] for key in USER_NOTIFICATION_KEYS})
    settings["user_id"] = user_id
    return settings


def save_notification_settings(user_id: int, values: dict[str, Any]) -> None:
    """Save only user-owned fields; SMTP credentials are admin-only."""
    init_db()
    clean = {key: values.get(key, NOTIFICATION_DEFAULTS[key])
             for key in USER_NOTIFICATION_KEYS}
    clean["user_id"] = user_id
    clean["updated_at"] = now_str()
    with _connect() as connection:
        columns = list(clean)
        assignments = ", ".join(f"{field} = excluded.{field}" for field in columns if field != "user_id")
        connection.execute(
            f"INSERT INTO notification_settings ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' for _ in columns)}) "
            f"ON CONFLICT(user_id) DO UPDATE SET {assignments}",
            tuple(clean[field] for field in columns),
        )


def should_notify(user_id: int, alert_key: str, cooldown_seconds: int = 900) -> bool:
    """True when this alert has not been delivered recently."""
    init_db()
    cutoff = (datetime.now() - timedelta(seconds=cooldown_seconds)).isoformat(sep=" ")
    with _connect() as connection:
        row = connection.execute(
            "SELECT 1 FROM notification_log WHERE user_id = ? AND alert_key = ? "
            "AND timestamp >= ? LIMIT 1",
            (user_id, alert_key, cutoff),
        ).fetchone()
    return row is None


def log_notification(user_id: int, channel: str, target: str, alert_key: str,
                     severity: str, message: str, status: str,
                     error: str = "") -> None:
    with _connect() as connection:
        connection.execute(
            "INSERT INTO notification_log (user_id, timestamp, channel, target, "
            "alert_key, severity, message, status, error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, now_str(), channel, target, alert_key, severity,
             message, status, error[:500]),
        )


def get_notification_log(user_id: int, limit: int = 100) -> pd.DataFrame:
    return query_df(
        "SELECT * FROM notification_log WHERE user_id = ? "
        "ORDER BY timestamp DESC, id DESC LIMIT ?", (user_id, limit)
    )


_TRIP_SENSOR_FIELDS = [
    "engine_temperature_c", "coolant_temperature_c", "battery_voltage_v",
    "oil_pressure", "fuel_level_pct", "engine_rpm", "vehicle_speed_kmh",
    "vibration_level",
]


def create_trip_summary(session_id: int, user_id: int, vehicle_id: int | None,
                        vehicle_number: str | None) -> int | None:
    """Turn a finished monitoring session into a stored drive report."""
    init_db()
    with _connect() as connection:
        session = connection.execute(
            "SELECT * FROM monitoring_sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if session is None:
            return None
        if session["user_id"] not in (None, user_id):
            return None
        rows = connection.execute(
            "SELECT * FROM sensor_readings WHERE session_id = ? "
            "ORDER BY timestamp, id", (session_id,)
        ).fetchall()
        if not rows:
            return None
        existing = connection.execute(
            "SELECT id FROM trips WHERE session_id = ? AND user_id = ?",
            (session_id, user_id),
        ).fetchone()
        if existing is not None:
            return int(existing[0])

        start = session["started_at"]
        stop = session["stopped_at"] or now_str()
        try:
            duration = round(
                (datetime.fromisoformat(stop) - datetime.fromisoformat(start)).total_seconds() / 60,
                1,
            )
        except ValueError:
            duration = None
        averages: dict[str, float] = {}
        for field in _TRIP_SENSOR_FIELDS:
            values = [float(row[field]) for row in rows if row[field] is not None]
            if values:
                averages[field] = round(sum(values) / len(values), 2)
        alert_counts = {
            str(row["severity"]): int(row["count"])
            for row in connection.execute(
                "SELECT severity, COUNT(*) AS count FROM alerts "
                "WHERE timestamp >= ? AND timestamp <= ? GROUP BY severity",
                (start, stop),
            ).fetchall()
        }
        prediction = connection.execute(
            "SELECT AVG(breakdown_probability) AS probability, COUNT(*) AS count "
            "FROM predictions WHERE timestamp >= ? AND timestamp <= ?", (start, stop)
        ).fetchone()

    summary = {
        "averages": averages,
        "alerts": alert_counts,
        "predictions": int(prediction["count"] or 0),
        "average_breakdown_probability": round(float(prediction["probability"] or 0), 1),
        "source": session["source"],
        "mode": session["mode"],
        "scenario": session["notes"],
    }
    with _connect() as connection:
        cursor = connection.execute(
            "INSERT INTO trips (session_id, user_id, vehicle_id, vehicle_number, "
            "started_at, stopped_at, readings_count, duration_minutes, summary, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, user_id, vehicle_id, vehicle_number, start, stop,
             len(rows), duration, json.dumps(summary, ensure_ascii=False), now_str()),
        )
        return int(cursor.lastrowid)


def get_trips(user_id: int, limit: int = 100) -> pd.DataFrame:
    return query_df(
        "SELECT * FROM trips WHERE user_id = ? ORDER BY started_at DESC, id DESC LIMIT ?",
        (user_id, limit),
    )


def get_trips_for_admin(limit: int = 100) -> pd.DataFrame:
    return query_df(
        "SELECT id, user_id, session_id, vehicle_number, started_at, stopped_at, "
        "readings_count, duration_minutes, created_at FROM trips "
        "ORDER BY started_at DESC, id DESC LIMIT ?",
        (limit,),
    )


def get_trip(trip_id: int, user_id: int) -> pd.DataFrame:
    return query_df(
        "SELECT * FROM trips WHERE id = ? AND user_id = ?", (trip_id, user_id)
    )


def delete_trip(user_id: int, trip_id: int) -> None:
    with _connect() as connection:
        connection.execute(
            "DELETE FROM trips WHERE id = ? AND user_id = ?", (trip_id, user_id)
        )


def get_users() -> pd.DataFrame:
    init_db()
    return query_df(
        "SELECT id, name, email, username, is_admin, created_at, last_login "
        "FROM users ORDER BY id"
    )


def delete_user(user_id: int) -> None:
    """Remove an account and everything linked to it (admin action)."""
    with _connect() as connection:
        vehicle_ids = [
            int(row[0]) for row in connection.execute(
                "SELECT id FROM vehicles WHERE user_id = ?", (user_id,)
            ).fetchall()
        ]
        for table in ("service_log", "fuel_log"):
            for vehicle_id in vehicle_ids:
                connection.execute(f"DELETE FROM {table} WHERE vehicle_id = ?", (vehicle_id,))
        for table in (
            "vehicles", "trips", "password_resets", "notification_settings",
            "notification_log", "login_history",
        ):
            connection.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        connection.execute("DELETE FROM users WHERE id = ?", (user_id,))


def database_stats() -> dict[str, int]:
    init_db()
    tables = {
        "readings": "sensor_readings",
        "predictions": "predictions",
        "diagnoses": "diagnoses",
        "alerts": "alerts",
        "sessions": "monitoring_sessions",
        "trips": "trips",
        "services": "service_log",
        "fuel_fills": "fuel_log",
        "logins": "login_history",
    }
    with _connect() as connection:
        return {
            key: int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for key, table in tables.items()
        }
