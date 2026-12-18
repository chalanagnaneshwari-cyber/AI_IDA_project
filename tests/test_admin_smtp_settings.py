"""SMTP sender credentials are configured by the admin, not by users."""

from __future__ import annotations

import sqlite3

from modules import auth, database, notifier


def test_users_cannot_override_admin_smtp_settings():
    user = auth.register("Email User", "email@example.com", "car12345", "car12345")
    database.save_app_settings({
        "smtp_host": "smtp.gmail.com", "smtp_port": 587,
        "smtp_user": "owner@gmail.com", "smtp_password": "app-password",
        "smtp_tls": 1,
    })

    # Mimic the user form, including stale credential fields from an old client.
    database.save_notification_settings(user["id"], {
        "email_enabled": 1, "email_to": "email@example.com", "min_severity": "WARNING",
        "smtp_host": "evil.example", "smtp_user": "attacker@example.com",
        "smtp_password": "stolen", "smtp_tls": 0,
    })

    effective = database.get_notification_settings(user["id"])
    assert effective["smtp_host"] == "smtp.gmail.com"
    assert effective["smtp_user"] == "owner@gmail.com"
    assert effective["smtp_password"] == "app-password"
    assert effective["smtp_tls"] == 1
    assert effective["email_to"] == "email@example.com"
    assert effective["email_enabled"] == 1
    assert effective["min_severity"] == "WARNING"
    assert database.get_app_settings()["smtp_user"] == "owner@gmail.com"


def test_test_smtp_uses_admin_settings_and_explicit_recipient(monkeypatch):
    database.save_app_settings({
        "smtp_host": "smtp.gmail.com", "smtp_user": "owner@gmail.com",
        "smtp_password": "app-password", "smtp_port": 587, "smtp_tls": 1,
    })
    captured: dict[str, object] = {}

    def fake_send(settings, subject, body):
        captured.update(settings)
        return "sent", "ok"

    monkeypatch.setattr(notifier, "_send_email", fake_send)

    result = notifier.test_smtp("receiver@example.com")
    assert result == {"channel": "email", "status": "sent", "detail": "ok"}
    assert captured["smtp_user"] == "owner@gmail.com"
    assert captured["smtp_password"] == "app-password"
    assert captured["email_to"] == "receiver@example.com"


def test_test_smtp_reports_missing_admin_host():
    result = notifier.test_smtp("receiver@example.com")
    assert result["status"] == "skipped"
    assert "SMTP host" in result["detail"]


def test_legacy_user_credentials_move_to_admin_settings_once(tmp_path, monkeypatch):
    path = str(tmp_path / "legacy_smtp.db")
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE notification_settings (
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
            updated_at TEXT NOT NULL
        );
        INSERT INTO users (name, email, username, password_hash, created_at)
        VALUES ('Legacy', 'legacy@example.com', 'legacy', 'hash', '2026-01-01');
        INSERT INTO notification_settings
            (user_id, email_to, smtp_host, smtp_user, smtp_password, updated_at)
        VALUES (1, 'legacy@example.com', 'smtp.gmail.com', 'sender@gmail.com',
                'old-app-password', '2026-01-01');
        """
    )
    connection.commit()
    connection.close()

    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()

    app = database.get_app_settings()
    assert app["smtp_host"] == "smtp.gmail.com"
    assert app["smtp_user"] == "sender@gmail.com"
    assert app["smtp_password"] == "old-app-password"

    check = sqlite3.connect(path)
    try:
        row = check.execute(
            "SELECT smtp_host, smtp_user, smtp_password FROM notification_settings"
        ).fetchone()
        assert row == ("", "", "")
    finally:
        check.close()

    database.save_app_settings({"smtp_user": "new@gmail.com"})
    database.init_db()
    assert database.get_app_settings()["smtp_user"] == "new@gmail.com"
