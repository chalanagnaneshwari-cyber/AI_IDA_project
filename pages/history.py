"""Prediction, diagnosis, reading and session history with exports."""

from __future__ import annotations

import ast
import json

import pandas as pd
import streamlit as st

from modules import auth, database
from modules.ui_helpers import csv_download, empty_state, page_header


def _parse_list(value) -> str:
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return ", ".join(str(item) for item in parsed)
        except (json.JSONDecodeError, TypeError):
            return value
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return "" if value is None else str(value)


def render() -> None:
    page_header(
        "Prediction History",
        "Browse stored predictions, manual diagnoses, sensor readings and monitoring sessions",
        "🗂️",
    )
    user = auth.current_user()

    stats = database.database_stats()
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Readings", stats["readings"])
    c2.metric("Predictions", stats["predictions"])
    c3.metric("Diagnoses", stats["diagnoses"])
    c4.metric("Alerts", stats["alerts"])
    c5.metric("Sessions", stats["sessions"])

    tab1, tab2, tab3, tab4 = st.tabs([
        "Predictions", "Diagnoses", "Sensor readings", "Sessions"
    ])

    with tab1:
        predictions = database.get_predictions(limit=1000, vehicle_id=auth.current_vehicle_number())
        if predictions.empty:
            empty_state("No predictions stored yet.")
        else:
            risk_filter = st.selectbox("Risk filter", ["ALL", "CRITICAL", "WARNING", "HEALTHY"], key="hist_risk")
            view = predictions.copy()
            if risk_filter != "ALL":
                view = view[view["risk_level"] == risk_filter]
            if view.empty:
                st.info("No predictions match this risk filter.")
            else:
                display = view[[
                    "id", "timestamp", "source_mode", "primary_fault", "risk_level",
                    "confidence", "breakdown_probability", "model_fault", "model_confidence",
                ]].copy()
                st.dataframe(display, width="stretch", hide_index=True)
                options = view["id"].tolist()
                selected = st.selectbox("Inspect prediction", options, key="hist_pred_select")
                if selected not in options:
                    selected = options[0]
                record = view[view["id"] == selected].iloc[0]
                st.markdown(f"**Fault:** {record['primary_fault']} · **Risk:** {record['risk_level']}")
                st.write("**Symptoms:**", _parse_list(record.get("symptoms")))
                st.write("**Rules:**", _parse_list(record.get("rules")))
                with st.expander("Full explanation"):
                    st.text(record.get("explanation") or "No explanation stored.")
                csv_download(view, "prediction_history.csv", "⬇️ Download predictions")

    with tab2:
        diagnoses = database.get_diagnoses(limit=1000)
        if diagnoses.empty:
            empty_state("No manual diagnoses stored yet.")
        else:
            display = diagnoses[[
                "id", "timestamp", "symptoms", "primary_fault", "risk_level", "confidence"
            ]].copy()
            st.dataframe(display, width="stretch", hide_index=True)
            csv_download(diagnoses, "diagnosis_history.csv", "⬇️ Download diagnoses")

    with tab3:
        readings = database.get_readings(limit=2000, vehicle_id=auth.current_vehicle_number())
        if readings.empty:
            empty_state("No sensor readings stored yet.")
        else:
            st.dataframe(readings, width="stretch", hide_index=True)
            csv_download(readings, "sensor_readings.csv", "⬇️ Download readings")

    with tab4:
        sessions = database.get_sessions(
            limit=200, user_id=user["id"] if user else None
        )
        if sessions.empty:
            empty_state("No monitoring sessions recorded yet.")
        else:
            st.dataframe(sessions, width="stretch", hide_index=True)
            csv_download(sessions, "monitoring_sessions.csv", "⬇️ Download sessions")
