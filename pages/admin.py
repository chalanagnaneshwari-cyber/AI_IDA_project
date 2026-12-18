"""Admin panel: manage accounts and inspect stored activity/records."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from modules import auth, database, notifier
from modules.ui_helpers import csv_download, empty_state, page_header


def render() -> None:
    page_header(
        "Admin Panel",
        "Account management and a read-only view of stored project data.",
        "🛡️",
    )
    if not auth.is_admin():
        st.warning("This area is available to the account administrator only.")
        return

    stats = database.database_stats()
    users = database.get_users()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Accounts", len(users))
    c2.metric("Readings", stats["readings"])
    c3.metric("Predictions", stats["predictions"])
    c4.metric("Alerts", stats["alerts"])
    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Sessions", stats["sessions"])
    c6.metric("Trip reports", stats["trips"])
    c7.metric("Service records", stats["services"])
    c8.metric("Fuel fills", stats["fuel_fills"])
    c9, c10, c11, c12 = st.columns(4)
    c9.metric("Login records", stats["logins"])

    st.subheader("Accounts")
    if users.empty:
        empty_state("No accounts yet.")
    else:
        display = users.copy()
        display["role"] = display["is_admin"].map({1: "admin", 0: "user"})
        st.dataframe(
            display[[
                "id", "name", "email", "username", "role", "created_at", "last_login",
            ]],
            width="stretch", hide_index=True,
        )
        csv_download(users, "accounts.csv", "⬇️ Download accounts")
        with st.expander("Remove an account"):
            st.caption("Deletes the account and all vehicles, trips, service, fuel and login-history records linked to it.")
            choices = {int(row["id"]): f"{row['name']} · @{row['username']}" for _, row in users.iterrows()}
            target = st.selectbox("Account", list(choices), format_func=lambda x: choices[x])
            if st.button("🗑️ Delete account", type="primary"):
                database.delete_user(int(target))
                st.success("Account removed.")
                st.rerun()

    st.divider()
    st.subheader("Login history")
    st.caption(
        "Successful sign-ins for every account, including the hidden Admin Portal. "
        "Rows labelled 'backfill' were imported from each account's previous last-login time."
    )
    history = database.get_login_history(limit=500)
    if history.empty:
        empty_state("No sign-ins recorded yet.")
    else:
        with st.expander("Filter login history"):
            role_filter = st.selectbox(
                "Role", ["All", "admin", "user"], key="login_history_role"
            )
            account_ids = {
                int(row["id"]): f"{row['username']} · {row['email']}"
                for _, row in users.iterrows()
            }
            account_filter = st.selectbox(
                "Account", [0, *account_ids],
                format_func=lambda value: (
                    "All accounts" if value == 0 else account_ids.get(value, str(value))
                ),
                key="login_history_account",
            )
        filtered = history
        if role_filter != "All":
            filtered = filtered[filtered["role"] == role_filter]
        if account_filter != 0:
            filtered = filtered[filtered["user_id"] == account_filter]
        if filtered.empty:
            empty_state("No entries match these filters.")
        else:
            st.dataframe(
                filtered[[
                    "id", "username", "email", "role", "login_at", "source", "status",
                ]],
                width="stretch", hide_index=True,
            )
            csv_download(filtered, "login_history.csv", "⬇️ Download login history")
        with st.expander("Remove login history"):
            choices = {
                int(row["id"]): f"#{int(row['id'])} · {row['username']} · {row['login_at']}"
                for _, row in history.iterrows()
            }
            target = st.selectbox(
                "Entry", list(choices), format_func=lambda value: choices[value],
                key="login_delete_entry",
            )
            if st.button("🗑️ Delete selected entry", type="primary", key="login_delete_one"):
                database.delete_login_entry(int(target))
                st.success("Login entry removed.")
                st.rerun()
            confirmed = st.checkbox(
                "I understand this removes every login record", key="login_clear_confirm"
            )
            if st.button(
                "🗑️ Clear all login history", disabled=not confirmed, key="login_clear_all"
            ):
                removed = database.clear_login_history()
                st.success(f"Removed {removed} login record(s).")
                st.rerun()

    st.divider()
    st.subheader("Email delivery (admin-only)")
    st.caption(
        "The SMTP server, sender email and app password are configured once here. "
        "Normal users only choose their own recipient address on the Alerts page. "
        "Credentials are stored locally in this demo."
    )
    smtp = database.get_app_settings()
    with st.form("admin_smtp_settings"):
        host = st.text_input(
            "SMTP host", value=smtp["smtp_host"], placeholder="smtp.gmail.com",
            key="admin_smtp_host",
        )
        port = st.number_input(
            "SMTP port", 1, 65535, smtp["smtp_port"], key="admin_smtp_port",
        )
        sender = st.text_input(
            "Sender email (SMTP username)", value=smtp["smtp_user"],
            placeholder="your@gmail.com", key="admin_smtp_user",
        )
        password = st.text_input(
            "App password", value=smtp["smtp_password"], type="password",
            key="admin_smtp_password",
        )
        tls = st.checkbox("Use STARTTLS", value=bool(smtp["smtp_tls"]), key="admin_smtp_tls")
        st.caption(
            "Gmail: host smtp.gmail.com, port 587, STARTTLS on, sender = your Gmail "
            "address, password = Google App Password (not your normal password)."
        )
        if st.form_submit_button("💾 Save email delivery settings", type="primary"):
            database.save_app_settings({
                "smtp_host": host.strip(), "smtp_port": int(port),
                "smtp_user": sender.strip(), "smtp_password": password,
                "smtp_tls": int(tls),
            })
            st.success("SMTP settings saved for all users.")
            st.rerun()
    test_to = st.text_input(
        "Test recipient", value=str((auth.current_user() or {}).get("email") or ""),
        key="admin_smtp_test_to",
    )
    if st.button("📧 Send test email", key="admin_smtp_test"):
        result = notifier.test_smtp(test_to)
        if result["status"] == "sent":
            st.success(f"email: {result['status']} — {result['detail']}")
        else:
            st.error(f"email: {result['status']} — {result['detail']}")

    st.divider()
    st.subheader("Registered vehicles")
    vehicles = database.get_all_vehicles(limit=500)
    if vehicles.empty:
        empty_state("No vehicles registered yet.")
    else:
        st.dataframe(vehicles, width='stretch', hide_index=True)
        csv_download(vehicles, "vehicles.csv", "Download vehicles")

    st.subheader("Diagnostic rule management (view)")
    st.caption("Rules are code-managed in modules/rule_engine.py for safety. You can review active rule IDs and logic here.")
    try:
        from modules.rule_engine import ALL_RULES
        rules = pd.DataFrame([
            {
                "rule_id": rule.rule_id,
                "fault": rule.fault,
                "severity": rule.severity,
                "category": rule.category,
                "when": "; ".join(condition["label"] for condition in rule.conditions)[:160],
            }
            for rule in ALL_RULES
        ])
        st.dataframe(rules, width="stretch", hide_index=True)
        csv_download(rules, "diagnostic_rules.csv", "Download rules")
    except Exception:
        st.info("Rule list unavailable.")

    st.subheader("Stored records")
    tabs = st.tabs(["Readings", "Predictions", "Alerts", "Sessions", "Trips"])
    with tabs[0]:
        _records(database.get_readings(limit=200), "readings.csv")
    with tabs[1]:
        _records(database.get_predictions(limit=200), "predictions.csv")
    with tabs[2]:
        _records(database.get_alerts(limit=200), "alerts.csv")
    with tabs[3]:
        _records(database.get_sessions(limit=100), "sessions.csv")
    with tabs[4]:
        _records(database.get_trips_for_admin(limit=100), "trips.csv")


def _records(frame, filename: str) -> None:
    if frame is None or frame.empty:
        empty_state("No records stored yet.")
        return
    st.dataframe(frame, width="stretch", hide_index=True)
    csv_download(frame, filename, f"⬇️ Download {filename}")
