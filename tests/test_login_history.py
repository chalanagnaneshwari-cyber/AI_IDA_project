"""Login history is recorded for every account and manageable by admins."""

from __future__ import annotations

import sqlite3

from modules import auth, database


def test_login_history_records_admin_and_normal_users():
    admin = auth.register("Admin User", "admin@example.com", "car12345", "car12345")
    normal = auth.register("Normal User", "normal@example.com", "car12345", "car12345")

    assert auth.authenticate("admin@example.com", "car12345", source="admin_portal")
    assert auth.authenticate("normal@example.com", "car12345")

    history = database.get_login_history()
    assert len(history) == 2
    assert database.database_stats()["logins"] == 2

    by_username = {row["username"]: row for _, row in history.iterrows()}
    assert by_username[admin["username"]]["role"] == "admin"
    assert by_username[admin["username"]]["source"] == "admin_portal"
    assert by_username[normal["username"]]["role"] == "user"
    assert by_username[normal["username"]]["source"] == "app"
    assert set(history["status"]) == {"success"}

    assert database.get_user(admin["id"])["last_login"] == (
        by_username[admin["username"]]["login_at"]
    )
    assert len(database.get_login_history(user_id=normal["id"])) == 1
    assert database.get_login_history(user_id=normal["id"]).iloc[0]["username"] == (
        normal["username"]
    )


def test_admin_can_delete_one_entry_or_clear_all():
    user = auth.register("Delete Logs", "logs@example.com", "car12345", "car12345")
    auth.authenticate("logs@example.com", "car12345")
    auth.authenticate(user["username"], "car12345")

    history = database.get_login_history()
    assert len(history) == 2
    oldest = int(history.iloc[-1]["id"])
    database.delete_login_entry(oldest)

    remaining = database.get_login_history()
    assert len(remaining) == 1
    assert oldest not in remaining["id"].tolist()

    assert database.clear_login_history() == 1
    assert database.get_login_history().empty


def test_legacy_last_login_is_backfilled_once_and_removed_with_account(
    tmp_path, monkeypatch
):
    path = str(tmp_path / "legacy_logins.db")
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            username TEXT NOT NULL COLLATE NOCASE UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL,
            last_login TEXT
        );
        INSERT INTO users (name, email, username, password_hash, created_at, last_login)
        VALUES ('Legacy User', 'legacy@example.com', 'legacyuser', 'hash',
                '2026-01-01 00:00:00', '2026-12-01 10:00:00');
        """
    )
    connection.commit()
    connection.close()

    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()

    history = database.get_login_history()
    assert len(history) == 1
    assert history.iloc[0]["source"] == "backfill"
    assert history.iloc[0]["login_at"] == "2026-12-01 10:00:00"

    database.init_db()
    assert len(database.get_login_history()) == 1  # no duplicate backfill

    database.delete_user(1)
    assert database.get_login_history().empty
