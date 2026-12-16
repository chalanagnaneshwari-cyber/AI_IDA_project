"""Manual symptom-based vehicle diagnosis with saved history."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from modules import auth, database
from modules.config import LIVE_SENSOR_FIELDS
from modules.rule_engine import SYMPTOM_CATALOG, diagnose_symptoms
from modules.ui_helpers import csv_download, empty_state, page_header, risk_badge
import json


def _render_result(result: dict) -> None:
    st.subheader("🩺 Diagnostic assessment")
    st.markdown(risk_badge(result["risk_level"]), unsafe_allow_html=True)
    st.write(f"**Most likely (rule-based hypothesis):** {result['primary_fault']}")
    st.write(f"**Confidence:** {result['confidence']:.0%}")
    st.write(f"**Explanation:** {result['explanation']}")
    st.caption("Rule-based hypothesis only — not a confirmed mechanical failure.")

    for index, item in enumerate(result["possible_faults"], start=1):
        with st.expander(
            f"{index}. {item['fault']} — {item['probability']:.0%} likelihood "
            f"({item['severity']})",
            expanded=(index == 1),
        ):
            st.progress(item["probability"])
            st.write("**Supporting symptoms:** " + ", ".join(item["symptoms"]))
            st.write("**Rules used:** " + ", ".join(item["rules"]))
            st.write("**Why:** " + " ".join(item["reasons"]))
            st.write("**Possible causes:**")
            for cause in item["causes"]:
                st.write(f"- {cause}")
            st.write("**Suggested solution:**")
            for action in item["actions"]:
                st.write(f"- {action}")


def render() -> None:
    page_header(
        "Manual Vehicle Diagnosis",
        "Select observed symptoms; the expert system ranks possible faults and records the session",
        "🔧",
    )

    st.subheader("✅ Select observed symptoms")
    selected: list[str] = []
    columns = st.columns(3)
    for index, (symptom_id, label) in enumerate(SYMPTOM_CATALOG):
        with columns[index % 3]:
            if st.checkbox(label, key=f"symptom_{symptom_id}"):
                selected.append(symptom_id)

    latest = database.get_readings(limit=1)
    use_readings = False
    if not latest.empty:
        use_readings = st.checkbox(
            "Use the latest stored reading as supporting sensor evidence",
            value=False,
            help="Clearly labelled as SIMULATED or REAL depending on the stored source.",
        )
        if use_readings:
            source_mode = latest.iloc[0].get("source_mode", "SIMULATION")
            st.caption(
                f"Latest reading source: **{source_mode}** at {latest.iloc[0]['timestamp']}"
            )

    st.divider()
    analyse_col, clear_col = st.columns([1, 4])
    with analyse_col:
        analyse = st.button("🔍 Analyse symptoms", type="primary", width="stretch",
                            disabled=not selected)
    with clear_col:
        if st.button("Clear selection", width="stretch"):
            for symptom_id, _ in SYMPTOM_CATALOG:
                st.session_state[f"symptom_{symptom_id}"] = False
            st.rerun()

    if not selected:
        empty_state("Select at least one symptom to run the diagnosis.")
    elif analyse:
        reading = None
        if use_readings and not latest.empty:
            row = latest.iloc[0]
            reading = {field: row.get(field) for field in LIVE_SENSOR_FIELDS}
            reading["coolant_level"] = row.get("coolant_level", "Normal")
        result = diagnose_symptoms(selected, reading)
        database.insert_diagnosis({
            "source": "MANUAL_SYMPTOMS",
            "symptoms": ", ".join(
                label for symptom_id, label in SYMPTOM_CATALOG if symptom_id in selected
            ),
            "primary_fault": result["primary_fault"],
            "risk_level": result["risk_level"],
            "confidence": result["confidence"],
            "result": result,
        })
        st.session_state["last_diagnosis"] = result
        st.success("Diagnosis saved to history.")

    if "last_diagnosis" in st.session_state:
        st.divider()
        _render_result(st.session_state["last_diagnosis"])
        result = st.session_state["last_diagnosis"]
        report = {
            "vehicle": auth.current_vehicle_number(),
            "result": result,
        }
        st.download_button("Download diagnosis report (JSON)", data=json.dumps(report, indent=2, default=str).encode("utf-8"), file_name="diagnosis_report.json", mime="application/json")
        if st.button("Save diagnosis report to history again"):
            database.insert_diagnosis({
                "source": "MANUAL_SYMPTOMS_SAVED",
                "symptoms": ", ".join(result.get("symptoms_used", [])),
                "primary_fault": result["primary_fault"],
                "risk_level": result["risk_level"],
                "confidence": result["confidence"],
                "result": result,
            })
            st.success("Diagnosis report saved.")

    st.divider()
    st.subheader("📚 Diagnostic history")
    history = database.get_diagnoses(limit=50)
    if history.empty:
        empty_state("No manual diagnoses recorded yet.")
    else:
        view = history[["id", "timestamp", "symptoms", "primary_fault", "risk_level", "confidence"]].copy()
        view["confidence"] = view["confidence"].map(lambda value: f"{float(value):.0%}")
        st.dataframe(view, width="stretch", hide_index=True)
        csv_download(history, "diagnostic_history.csv", "⬇️ Download diagnostic history")
