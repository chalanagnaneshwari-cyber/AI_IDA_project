"""Explainable AI page: why did the system predict this fault?"""

from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from modules import auth, database, prediction_model
from modules.config import LIVE_SENSOR_FIELDS, SENSOR_SPECS, SIMULATION_MODE, format_value
from modules.explanation_engine import build_explanation
from modules.rule_engine import forward_chain
from modules.sensor_simulator import simulate_reading
from modules.ui_helpers import (
    data_source_banner,
    empty_state,
    navigate_to,
    page_header,
    risk_badge,
    show_chart,
)


def _reading_from_row(row: pd.Series) -> dict:
    reading = {field: row.get(field) for field in LIVE_SENSOR_FIELDS}
    reading["coolant_level"] = row.get("coolant_level", "Normal")
    reading["source_mode"] = row.get("source_mode", SIMULATION_MODE)
    return reading


def _store_prediction(reading: dict) -> int:
    model_result = prediction_model.predict(reading)
    rules = forward_chain(reading)
    explanation = build_explanation(reading, model_result=model_result, rule_result=rules)
    return database.insert_prediction({
        "timestamp": reading.get("timestamp"),
        "source_mode": reading.get("source_mode", SIMULATION_MODE),
        "vehicle_id": reading.get("vehicle_id"),
        **{field: reading.get(field) for field in LIVE_SENSOR_FIELDS},
        "model_fault": model_result.get("model_fault"),
        "model_confidence": model_result.get("model_confidence"),
        "breakdown_probability": model_result.get("breakdown_probability"),
        "primary_fault": explanation["primary_fault"],
        "risk_level": explanation["risk_level"],
        "confidence": explanation["confidence"],
        "symptoms": explanation["symptoms"],
        "causes": explanation["causes"],
        "actions": explanation["actions"],
        "rules": [rule["rule_id"] for rule in explanation["triggered_rules"]],
        "explanation": explanation["explanation_text"],
    })


def render() -> None:
    page_header(
        "Explainable AI",
        "Detected symptoms · important readings · rule trace · contributing factors · reason · solution",
        "🧠",
    )

    predictions = database.get_predictions(limit=200)
    if predictions.empty:
        empty_state("No predictions found. Run one on the AI Prediction page, or generate a labelled demo below.")
        if st.button("🧪 Generate labelled demo prediction (SIMULATED DATA)", type="primary"):
            reading = simulate_reading(
                "mixed_critical", seed=7, vehicle_id=auth.current_vehicle_number()
            )
            new_id = _store_prediction(reading)
            st.session_state["selected_prediction_id"] = new_id
            st.rerun()
        return

    options = predictions["id"].tolist()
    labels = {
        int(row["id"]): (
            f"#{int(row['id'])} · {row['timestamp']} · {row['primary_fault']} "
            f"({row['risk_level']})"
        )
        for _, row in predictions.iterrows()
    }
    default_id = st.session_state.get("selected_prediction_id")
    if default_id not in options:
        default_id = options[0]
    selected_id = st.selectbox(
        "Select a prediction to explain", options,
        index=options.index(default_id), format_func=lambda value: labels[int(value)],
    )
    st.session_state["selected_prediction_id"] = selected_id

    row = predictions[predictions["id"] == selected_id].iloc[0]
    reading = _reading_from_row(row)
    source_mode = str(row.get("source_mode") or SIMULATION_MODE)
    data_source_banner(source_mode, True)

    model_result = prediction_model.predict(reading)
    rules = forward_chain(reading)
    explanation = build_explanation(reading, model_result=model_result, rule_result=rules)

    head_col1, head_col2, head_col3 = st.columns([2, 1, 1])
    with head_col1:
        st.subheader(str(explanation["primary_fault"]))
    with head_col2:
        st.markdown(risk_badge(explanation["risk_level"]), unsafe_allow_html=True)
    with head_col3:
        st.metric("Confidence", f"{explanation['confidence']:.0%}")

    st.info(f"**Reason summary:** {explanation['agreement']}")

    st.divider()
    st.markdown("### 1️⃣ Detected symptoms")
    for symptom in explanation["symptoms"]:
        st.write(f"- {symptom}")

    st.markdown("### 2️⃣ Important sensor readings")
    sensor_frame = pd.DataFrame(explanation["important_sensors"])[
        ["label", "value", "status", "importance", "share_pct"]
    ].rename(columns={
        "label": "Sensor", "value": "Reading", "status": "Status",
        "importance": "Model importance", "share_pct": "Heuristic share (%)",
    })
    st.dataframe(sensor_frame, width="stretch", hide_index=True)
    st.caption(
        "Contribution share = global Random Forest importance × threshold severity, "
        "normalised across sensors. It is a transparent heuristic, not SHAP."
    )

    st.markdown("### 3️⃣ Rules triggered")
    if not explanation["triggered_rules"]:
        st.success("No diagnostic rule was triggered for this reading.")
    else:
        for rule in explanation["triggered_rules"]:
            with st.expander(f"`{rule['rule_id']}` → {rule['fault']} ({rule['severity']})", expanded=False):
                st.write(f"**Reason:** {rule['reason']}")
                st.write("**Conditions checked:**")
                for condition in rule["conditions"]:
                    mark = "✅" if condition["passed"] else "❌"
                    st.write(f"- {mark} {condition['label']} — observed: {condition['actual']}")
                st.write(f"**Rule confidence:** {rule['confidence']:.0%}")

    st.markdown("### 4️⃣ Main contributing factors")
    if explanation["contributing_factors"]:
        for factor in explanation["contributing_factors"]:
            st.write(f"- {factor}")
    else:
        st.write("- No single sensor dominated; the result follows the model output and rule logic.")

    st.markdown("### 5️⃣ Reason behind the prediction")
    st.write(explanation["reason"])
    st.caption(
        "This is an evidence-based hypothesis. Rules use fixed engineering-style "
        "thresholds and the classifier is trained on a synthetic academic dataset."
    )

    st.markdown("### 6️⃣ Recommended solution")
    for action in explanation["recommended_solution"]:
        st.write(f"- {action}")
    st.markdown("**Possible causes considered**")
    for cause in explanation["causes"]:
        st.write(f"- {cause}")

    st.divider()
    importance_col, metrics_col = st.columns([1, 1])
    with importance_col:
        importances = prediction_model.feature_importance()
        if importances:
            frame = pd.DataFrame(importances, columns=["Feature", "Importance"]).sort_values("Importance")
            figure = go.Figure(go.Bar(
                x=frame["Importance"], y=frame["Feature"], orientation="h", marker_color="#38bdf8"
            ))
            figure.update_layout(title="Global model feature importance", xaxis_title="Importance")
            show_chart(figure, height=330)
    with metrics_col:
        metrics = prediction_model.model_metrics()
        if metrics:
            st.subheader("Model evaluation (held-out test set)")
            st.write(
                f"- Accuracy: **{metrics['accuracy'] * 100:.1f}%**\n"
                f"- Balanced accuracy: {metrics['balanced_accuracy'] * 100:.1f}%\n"
                f"- Precision (weighted): {metrics['precision_weighted']:.3f}\n"
                f"- Recall (weighted): {metrics['recall_weighted']:.3f}\n"
                f"- F1 (weighted): {metrics['f1_weighted']:.3f}\n"
                f"- F1 (macro): {metrics['f1_macro']:.3f}"
            )
            st.caption(
                "High headline accuracy reflects a synthetic, rule-generated dataset. "
                "Inspect per-class recall in the README before drawing conclusions."
            )

    with st.expander("📄 Full explanation text"):
        st.text(explanation["explanation_text"])
        st.download_button(
            "Download explanation (.txt)",
            data=explanation["explanation_text"].encode("utf-8"),
            file_name=f"explanation_{int(selected_id)}.txt",
            mime="text/plain",
        )

    if st.button("View prediction history →", width="stretch"):
        navigate_to("11 · Prediction History")
