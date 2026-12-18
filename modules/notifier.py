"""Deliver critical alerts beyond the dashboard.

Supported channels: email (SMTP), Telegram bot, and a generic JSON webhook
(which can be an SMS gateway). Settings and delivery attempts are stored in
SQLite; no credentials are bundled with the project.
"""

from __future__ import annotations

import json
import smtplib
import ssl
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage
from typing import Any

from . import database

_SEVERITY_RANK = {"INFO": 0, "WARNING": 1, "CRITICAL": 2}


def _message(alert: dict[str, Any], vehicle: str) -> tuple[str, str]:
    severity = str(alert.get("severity") or "ALERT").upper()
    sensor = alert.get("sensor") or "Vehicle sensor"
    value = alert.get("value") or ""
    text = alert.get("message") or "A vehicle alert was triggered."
    subject = f"[{severity}] {sensor} — {vehicle or 'your vehicle'}"
    body = (
        f"{subject}\n\n{text}\n"
        f"Reading: {value or 'n/a'}\n"
        f"Vehicle: {vehicle or 'not specified'}\n"
        f"Source: {alert.get('source_mode', 'MONITORING')}\n"
    )
    return subject, body


def _send_email(settings: dict[str, Any], subject: str, body: str) -> tuple[str, str]:
    host = str(settings.get("smtp_host") or "").strip()
    recipient = str(settings.get("email_to") or "").strip()
    user = str(settings.get("smtp_user") or "").strip()
    password = str(settings.get("smtp_password") or "")
    missing = []
    if not host:
        missing.append("SMTP host")
    if not recipient:
        missing.append("recipient (Send to)")
    if missing:
        return "skipped", f"{', '.join(missing)} required. Save delivery settings first."
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = user or "car-alerts@localhost"
    message["To"] = recipient
    message.set_content(body)
    port = int(settings.get("smtp_port") or 587)
    with smtplib.SMTP(host, port, timeout=12) as client:
        if settings.get("smtp_tls"):
            client.starttls(context=ssl.create_default_context())
        if user:
            client.login(user, password)
        client.send_message(message)
    return "sent", recipient


def _send_telegram(settings: dict[str, Any], body: str) -> tuple[str, str]:
    token = str(settings.get("telegram_token") or "").strip()
    chat_id = str(settings.get("telegram_chat_id") or "").strip()
    if not token or not chat_id:
        return "skipped", "Bot token and chat id are required"
    url = (
        f"https://api.telegram.org/bot{token}/sendMessage"
        f"?{urllib.parse.urlencode({'chat_id': chat_id, 'text': body})}"
    )
    request = urllib.request.Request(url, method="POST")
    with urllib.request.urlopen(request, timeout=12) as response:
        if response.status != 200:
            return "failed", f"Telegram returned {response.status}"
    return "sent", chat_id


def _send_webhook(settings: dict[str, Any], subject: str, body: str) -> tuple[str, str]:
    url = str(settings.get("webhook_url") or "").strip()
    if not url:
        return "skipped", "Webhook URL is required"
    payload = json.dumps({"subject": subject, "message": body}).encode("utf-8")
    request = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        if response.status >= 300:
            return "failed", f"Webhook returned {response.status}"
    return "sent", url[:120]


def notify_alert(
    alert: dict[str, Any],
    user_id: int,
    vehicle: str = "",
    force: bool = False,
) -> list[dict[str, str]]:
    """Send one alert through every enabled channel. Never raises on failure."""
    settings = database.get_notification_settings(user_id)
    severity = str(alert.get("severity") or "INFO").upper()
    if _SEVERITY_RANK.get(severity, 0) < _SEVERITY_RANK.get(
        str(settings.get("min_severity") or "CRITICAL").upper(), 2
    ):
        return []
    key = str(alert.get("alert_key") or f"{alert.get('sensor')}:{severity}")
    if not force and not database.should_notify(user_id, key):
        return []

    subject, body = _message(alert, vehicle)
    senders = []
    if settings.get("email_enabled"):
        senders.append(("email", lambda: _send_email(settings, subject, body)))
    if settings.get("telegram_enabled"):
        senders.append(("telegram", lambda: _send_telegram(settings, body)))
    if settings.get("webhook_enabled"):
        senders.append(("webhook", lambda: _send_webhook(settings, subject, body)))

    results: list[dict[str, str]] = []
    for channel, sender in senders:
        status, detail = "failed", ""
        try:
            status, detail = sender()
        except (smtplib.SMTPException, urllib.error.URLError, OSError, ValueError) as exc:
            status, detail = "failed", str(exc)
        database.log_notification(
            user_id, channel, detail, key, severity, subject, status,
            "" if status == "sent" else detail,
        )
        results.append({"channel": channel, "status": status, "detail": detail})
    return results


def test_channel(user_id: int, channel: str) -> dict[str, str]:
    """Send a fake critical alert to check a configured channel."""
    alert = {
        "severity": "CRITICAL", "sensor": "Notification test",
        "message": "This is a test alert from your vehicle intelligence app.",
        "value": "n/a", "source_mode": "TEST", "alert_key": f"test:{channel}",
    }
    results = notify_alert(alert, user_id, "Test Car", force=True)
    for result in results:
        if result["channel"] == channel:
            return result
    return {"channel": channel, "status": "not enabled", "detail": "Enable and configure the channel first."}


def test_smtp(recipient: str) -> dict[str, str]:
    """Test the admin-configured SMTP sender against an explicit recipient."""
    settings = dict(database.get_app_settings())
    settings["email_to"] = str(recipient or "").strip()
    subject, body = _message(
        {
            "severity": "CRITICAL", "sensor": "Notification test",
            "message": "This is a test alert from your vehicle intelligence app.",
            "value": "n/a", "source_mode": "TEST", "alert_key": "test:email",
        },
        "Test Car",
    )
    try:
        status, detail = _send_email(settings, subject, body)
    except (smtplib.SMTPException, OSError, ValueError) as exc:
        status, detail = "failed", str(exc)
    return {"channel": "email", "status": status, "detail": detail}
