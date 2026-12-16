"""Trip reports: one saved drive report per finished monitoring session."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from modules import auth, database
from modules.config import SENSOR_SPECS
from modules.ui_helpers import empty_state, page_header


def render() -> None:
    page_header(
        "Trip Reports",
        "Every finished monitoring session becomes a replayable drive report.",
        "🧾",
    )
    user = auth.current_user()
    if not user:
        st.warning("Please log in to view trip reports.")
        return

    st.subheader("Save a finished session")
    sessions = database.get_sessions(limit=100, user_id=user["id"])
    existing = database.get_trips(user["id"])
    done = sessions[(sessions["stopped_at"].notna()) &
                    (sessions["status"] != "RUNNING")] if not sessions.empty else pd.DataFrame()
    if done.empty:
        st.caption("No finished sessions yet. Stop a Live Monitoring session to create one.")
    else:
        choices = {int(row["id"]): f"#{int(row['id'])} · {row['started_at']} · {row['notes'] or row['source']}"
                   for _, row in done.iterrows()}
        chosen = st.selectbox("Session", list(choices), format_func=lambda x: choices[x])
        vehicle = auth.current_vehicle() or {}
        if st.button("🧾 Create trip report", type="primary"):
            trip_id = database.create_trip_summary(
                chosen, user["id"], vehicle.get("id"), vehicle.get("vehicle_number")
            )
            if trip_id:
                st.success("Trip report saved.")
                st.rerun()
            else:
                st.error("That session has no stored readings to summarise.")

    st.divider()
    st.subheader("Saved reports")
    trips = database.get_trips(user["id"])
    if trips.empty:
        empty_state("No trip reports yet.")
        return

    options = trips["id"].tolist()
    selected = st.selectbox("Trip", options, format_func=lambda x: (
        f"#{x} · {trips.loc[trips['id'] == x, 'started_at'].iloc[0]} · "
        f"{trips.loc[trips['id'] == x, 'vehicle_number'].iloc[0] or 'unspecified'}"
    ))
    row = trips[trips["id"] == selected].iloc[0]
    summary = json.loads(row["summary"])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Vehicle", row["vehicle_number"] or "Not specified")
    c2.metric("Readings", int(row["readings_count"]))
    c3.metric("Duration", f"{float(row['duration_minutes']):.1f} min" if row["duration_minutes"] else "n/a")
    alerts = summary.get("alerts", {})
    c4.metric("Alerts", int(sum(alerts.values())))

    st.caption(
        f"Started {row['started_at']} · Stopped {row['stopped_at']} · "
        f"Source: {summary.get('source', 'n/a')} · Scenario: {summary.get('scenario') or 'n/a'} · "
        f"Average breakdown probability: {summary.get('average_breakdown_probability', 0):.1f}%"
    )

    averages = summary.get("averages", {})
    if averages:
        st.subheader("Average sensor readings")
        frame = pd.DataFrame([
            {
                "Sensor": SENSOR_SPECS[field]["label"],
                "Average": value,
                "Unit": SENSOR_SPECS[field]["unit"],
            }
            for field, value in averages.items() if field in SENSOR_SPECS
        ])
        st.dataframe(frame, width="stretch", hide_index=True)

    if alerts:
        st.markdown("**Alerts during this trip:** " + ", ".join(
            f"{severity}: {count}" for severity, count in alerts.items()
        ))
    st.markdown(f"**AI predictions during this trip:** {summary.get('predictions', 0)}")

    trip_data = {
        key: value.item() if hasattr(value, "item") else value
        for key, value in dict(row).items()
    }
    st.download_button(
        "⬇️ Download trip report (JSON)",
        data=json.dumps(
            {"trip": trip_data, "summary": summary}, indent=2, default=str
        ).encode("utf-8"),
        file_name=f"trip_{int(selected)}.json",
        mime="application/json",
    )
    if st.button("Delete this report"):
        database.delete_trip(user["id"], int(selected))
        st.success("Trip report deleted.")
        st.rerun()
