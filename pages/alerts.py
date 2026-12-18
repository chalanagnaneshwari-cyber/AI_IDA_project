"""Live alert and notification centre with acknowledgement and history."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from modules import alert_manager, auth, database, notifier
from modules.ui_helpers import (
    csv_download,
    empty_state,
    page_header,
    severity_badge,
)


def render() -> None:
    page_header(
        "Alerts & Notifications",
        "Automatic threshold alerts with severity, timestamps, de-duplication and acknowledgement",
        "🚨",
    )

    vehicle_id = auth.current_vehicle_number()
    summary = alert_manager.alert_summary(vehicle_id=vehicle_id)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Active alerts", summary["active"])
    c2.metric("Critical", summary["CRITICAL"])
    c3.metric("Warning", summary["WARNING"])
    all_alerts = database.get_alerts(limit=5000, vehicle_id=vehicle_id)
    acknowledged = int(all_alerts["acknowledged"].sum()) if not all_alerts.empty else 0
    c4.metric("Acknowledged (all time)", acknowledged)

    st.caption(
        "Identical active alerts are folded into one record for 120 seconds and show "
        "an occurrence count, preventing dashboard flooding."
    )
    st.divider()

    st.subheader("🔴 Active alerts")
    active = database.get_active_alerts(vehicle_id=vehicle_id)
    if active.empty:
        st.success("🟢 No active alerts. All monitored values are within their normal ranges.")
    else:
        for _, row in active.iterrows():
            col1, col2 = st.columns([5, 1])
            with col1:
                st.markdown(
                    f'<div class="card alert-{str(row["severity"]).lower()}">'
                    f'{severity_badge(row["severity"])} <b>{row["sensor"]}</b> — {row["message"]}<br>'
                    f'<span class="small">First: {row["timestamp"]} · Last: {row["last_seen"]} · '
                    f'Value: {row["value"]} · Occurrences: {row["occurrences"]} · '
                    f'Source: {row["source_mode"]}</span></div>',
                    unsafe_allow_html=True,
                )
            with col2:
                if st.button("Acknowledge", key=f"ack_{int(row['id'])}", width="stretch"):
                    database.acknowledge_alert(int(row["id"]))
                    st.rerun()
        if st.button("Acknowledge all active alerts", type="primary"):
            count = database.acknowledge_all_alerts()
            st.success(f"Acknowledged {count} alert(s).")
            st.rerun()

    st.divider()
    st.subheader("📜 Alert history")
    if all_alerts.empty:
        empty_state("No alerts recorded yet.")
    else:
        severity_filter = st.selectbox("Severity filter", ["ALL", "CRITICAL", "WARNING", "INFO"])
        state_filter = st.selectbox("Status filter", ["ALL", "ACTIVE", "ACKNOWLEDGED"])
        view = all_alerts.copy()
        if severity_filter != "ALL":
            view = view[view["severity"] == severity_filter]
        if state_filter == "ACTIVE":
            view = view[view["acknowledged"] == 0]
        elif state_filter == "ACKNOWLEDGED":
            view = view[view["acknowledged"] == 1]
        display = view[[
            "id", "timestamp", "last_seen", "severity", "sensor", "message",
            "value", "occurrences", "acknowledged", "source_mode",
        ]].copy()
        st.dataframe(display, width="stretch", hide_index=True)
        csv_download(view, "alert_history.csv", "⬇️ Download alert history")

    _delivery_settings()


def _delivery_settings() -> None:
    """Configure and test email / Telegram / webhook alert delivery."""
    user = auth.current_user()
    if not user:
        return
    st.divider()
    st.subheader("📨 Deliver alerts to me")
    st.caption(
        "Critical alerts can be sent to email, a Telegram bot, or a JSON webhook "
        "(use an SMS gateway URL for SMS). Credentials are stored locally in this demo."
    )
    settings = database.get_notification_settings(user["id"])
    with st.form("notification_settings"):
        severity = st.selectbox(
            "Minimum severity to send", ["CRITICAL", "WARNING", "INFO"],
            index=["CRITICAL", "WARNING", "INFO"].index(
                str(settings["min_severity"])
            ) if settings["min_severity"] in ["CRITICAL", "WARNING", "INFO"] else 0,
        )
        st.markdown("**Email (SMTP)**")
        email_enabled = st.checkbox("Send email alerts", value=bool(settings["email_enabled"]))
        email_to = st.text_input("Send to (recipient email)", value=settings["email_to"] or "",
                                 placeholder="receiver@example.com")
        smtp_host = st.text_input("SMTP host", value=settings["smtp_host"] or "", placeholder="smtp.gmail.com")
        smtp_port = st.number_input("SMTP port", 1, 65535, int(settings["smtp_port"] or 587))
        smtp_user = st.text_input("SMTP username (sender email)", value=settings["smtp_user"] or "",
                                  placeholder="your@gmail.com")
        smtp_password = st.text_input(
            "SMTP password / app password", value=settings["smtp_password"] or "", type="password"
        )
        smtp_tls = st.checkbox("Use STARTTLS", value=bool(settings["smtp_tls"]))
        st.caption("Gmail: host smtp.gmail.com, port 587, STARTTLS on, username = your Gmail, password = Google App Password. Click Save before testing.")

        st.markdown("**Telegram**")
        telegram_enabled = st.checkbox(
            "Send Telegram alerts", value=bool(settings["telegram_enabled"])
        )
        telegram_token = st.text_input(
            "Bot token", value=settings["telegram_token"] or "", type="password"
        )
        telegram_chat_id = st.text_input("Chat id", value=settings["telegram_chat_id"] or "")

        st.markdown("**Webhook / SMS gateway**")
        webhook_enabled = st.checkbox(
            "Send webhook alerts", value=bool(settings["webhook_enabled"])
        )
        webhook_url = st.text_input("Webhook URL", value=settings["webhook_url"] or "")

        if st.form_submit_button("💾 Save delivery settings", type="primary"):
            database.save_notification_settings(user["id"], {
                "min_severity": severity,
                "email_enabled": int(email_enabled), "email_to": email_to.strip(),
                "smtp_host": smtp_host.strip(), "smtp_port": int(smtp_port),
                "smtp_user": smtp_user.strip(), "smtp_password": smtp_password,
                "smtp_tls": int(smtp_tls),
                "telegram_enabled": int(telegram_enabled),
                "telegram_token": telegram_token.strip(),
                "telegram_chat_id": telegram_chat_id.strip(),
                "webhook_enabled": int(webhook_enabled), "webhook_url": webhook_url.strip(),
            })
            st.success("Delivery settings saved.")
            st.rerun()

    st.caption("Saved but not delivering yet? Send a test alert:")
    test_cols = st.columns(3)
    for column, channel in zip(test_cols, ["email", "telegram", "webhook"]):
        with column:
            if st.button(f"Test {channel}", key=f"test_{channel}", width="stretch"):
                result = notifier.test_channel(user["id"], channel)
                if result["status"] == "sent":
                    st.success(f"{channel}: sent")
                else:
                    st.error(f"{channel}: {result['status']} — {result.get('detail', '')}")

    log = database.get_notification_log(user["id"], limit=50)
    if not log.empty:
        st.markdown("**Recent delivery attempts**")
        st.dataframe(
            log[["timestamp", "channel", "severity", "status", "error"]],
            width="stretch", hide_index=True,
        )
