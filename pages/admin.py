"""Admin panel: manage accounts and inspect stored activity/records."""

from __future__ import annotations

import streamlit as st

from modules import auth, database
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
            st.caption("Deletes the account and all vehicles, trips, service and fuel records linked to it.")
            choices = {int(row["id"]): f"{row['name']} · @{row['username']}" for _, row in users.iterrows()}
            target = st.selectbox("Account", list(choices), format_func=lambda x: choices[x])
            if st.button("🗑️ Delete account", type="primary"):
                database.delete_user(int(target))
                st.success("Account removed.")
                st.rerun()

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
        from modules.rule_engine import RULES
        rules = pd.DataFrame([{ 'rule_id': r.get('id'), 'fault': r.get('fault'), 'severity': r.get('severity',''), 'when': str(r.get('when'))[:140]} for r in RULES])
        st.dataframe(rules, width='stretch', hide_index=True)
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
