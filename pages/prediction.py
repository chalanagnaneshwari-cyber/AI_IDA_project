"""AI breakdown prediction page using the trained model plus diagnostic rules."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from modules import auth, database, prediction_model
from modules.config import (
    LIVE_SENSOR_FIELDS,
    SENSOR_SPECS,
    SIMULATION_MODE,
    format_value,
)
from modules.data_processing import DEFAULT_VEHICLE, reading_from_form, overall_health
from modules.explanation_engine import build_explanation
from modules.rule_engine import forward_chain
from modules.ui_helpers import (
    data_source_banner,
    navigate_to,
    page_header,
    risk_badge,
    show_chart,
)
import plotly.graph_objects as go


def _manual_form() -> tuple[dict, dict]:
    st.subheader("🔧 Vehicle and sensor inputs")
    saved = auth.current_vehicle() or {}
    this_year = datetime.now().year
    saved_age = (
        this_year - int(saved["manufacture_year"])
        if saved.get("manufacture_year") else DEFAULT_VEHICLE["vehicle_age_years"]
    )
    default_age = max(0, min(30, saved_age))
    default_mileage = int(saved.get("mileage_km") or DEFAULT_VEHICLE["mileage_km"])
    defaults = {
        "engine_temperature_c": 92.0,
        "engine_rpm": 1800.0,
        "battery_voltage_v": 13.4,
        "oil_pressure": 45.0,
        "fuel_level_pct": 65.0,
        "vehicle_speed_kmh": 70.0,
        "coolant_temperature_c": 96.0,
        "vibration_level": 1.6,
        "tire_pressure_psi": 33.0,
        "brake_temperature_c": 120.0,
        "ev_battery_health_pct": 90.0,
        "motor_temperature_c": 70.0,
    }
    left, right = st.columns(2)
    reading: dict = {}
    half = (len(LIVE_SENSOR_FIELDS) + 1) // 2
    with left:
        for field in LIVE_SENSOR_FIELDS[:half]:
            spec = SENSOR_SPECS[field]
            default = float(defaults.get(field, (float(spec["min"]) + float(spec["max"])) / 2))
            step = 1.0 if field in {"engine_rpm", "vehicle_speed_kmh", "brake_temperature_c"} else 0.1
            reading[field] = st.number_input(
                f"{spec['icon']} {spec['label']} ({spec['unit']})",
                min_value=float(spec["min"]), max_value=float(spec["max"]),
                value=default, step=step,
                key=f"pred_{field}",
            )
        reading["coolant_level"] = st.selectbox("Coolant level", ["Normal", "Low"], key="pred_coolant_level")
    with right:
        for field in LIVE_SENSOR_FIELDS[half:]:
            spec = SENSOR_SPECS[field]
            default = float(defaults.get(field, (float(spec["min"]) + float(spec["max"])) / 2))
            step = 1.0 if field in {"engine_rpm", "vehicle_speed_kmh", "brake_temperature_c"} else 0.1
            reading[field] = st.number_input(
                f"{spec['icon']} {spec['label']} ({spec['unit']})",
                min_value=float(spec["min"]), max_value=float(spec["max"]),
                value=default, step=step,
                key=f"pred_{field}",
            )
        st.markdown("##### Vehicle context")
        vehicle = {
            "vehicle_age_years": st.number_input("Vehicle age (years)", 0, 30, default_age, key="pred_age"),
            "mileage_km": st.number_input("Mileage (km)", 0, 500000, default_mileage, step=1000, key="pred_mileage"),
            "ambient_temperature_c": st.number_input("Ambient temperature (°C)", -10.0, 60.0, DEFAULT_VEHICLE["ambient_temperature_c"], key="pred_ambient"),
        }
    return reading_from_form(reading), vehicle


def render() -> None:
    page_header(
        "AI Breakdown Prediction",
        "Trained classifier + expert rules → fault hypothesis, risk, confidence and evidence",
        "🤖",
    )
    saved_car = auth.current_vehicle()
    if saved_car:
        st.caption(f"🚙 Predictions are tagged with your vehicle: **{auth.vehicle_label(saved_car)}**")

    mode = st.radio(
        "Input source",
        ["Manual sensor entry", "Use latest monitoring reading (clearly labelled by source)"],
        horizontal=True,
    )
    reading = None
    vehicle = None
    source_mode = "MANUAL"

    if mode.startswith("Manual"):
        reading, vehicle = _manual_form()
    else:
        stored = database.get_readings(limit=1)
        if stored.empty:
            st.info("No stored readings. Start Live Monitoring or switch to manual entry.")
            return
        row = stored.iloc[0]
        reading = {field: row.get(field) for field in LIVE_SENSOR_FIELDS}
        reading["coolant_level"] = row.get("coolant_level", "Normal")
        source_mode = row.get("source_mode", SIMULATION_MODE)
        data_source_banner(source_mode, True)
        st.dataframe(pd.DataFrame([reading]), width="stretch", hide_index=True)

    st.divider()
    if not st.button("🔍 Run AI prediction", type="primary", width="stretch"):
        metrics = prediction_model.model_metrics()
        if metrics:
            st.caption(
                f"Model: Random Forest · test accuracy {metrics['accuracy'] * 100:.1f}% · "
                f"weighted F1 {metrics['f1_weighted']:.3f}. "
                "Accuracy is high because the dataset is synthetic and rule-generated; "
                "rare classes have lower recall."
            )
        return

    model_result = prediction_model.predict(reading, vehicle)
    rules = forward_chain(reading)
    explanation = build_explanation(reading, vehicle, model_result, rules)

    saved = auth.current_vehicle() or {}
    vehicle_id = st.session_state.get("current_reading", {}).get("vehicle_id")
    if mode.startswith("Manual") and saved.get("vehicle_number"):
        vehicle_id = saved["vehicle_number"]

    database.insert_prediction({
        "timestamp": st.session_state.get("current_reading", {}).get("timestamp"),
        "source_mode": source_mode,
        "vehicle_id": vehicle_id or "MANUAL_INPUT",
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
    # Select this record on the explanation page.
    st.session_state["selected_prediction_id"] = None

    st.subheader("🧾 Prediction result")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(risk_badge(explanation["risk_level"]), unsafe_allow_html=True)
        st.metric("Risk level", explanation["risk_level"])
    with c2:
        st.metric("Possible fault", explanation["primary_fault"])
    with c3:
        st.metric("Confidence", f"{explanation['confidence']:.0%}")
    with c4:
        probability = explanation.get("breakdown_probability")
        st.metric("Breakdown probability", f"{probability:.1f}%" if probability is not None else "n/a")

    st.info(f"🩺 Estimated health: **{overall_health(reading, probability):.1f}%** · {explanation['agreement']}")

    detail_col1, detail_col2 = st.columns(2)
    with detail_col1:
        st.markdown("**Symptoms detected**")
        for symptom in explanation["symptoms"]:
            st.write(f"- {symptom}")
        st.markdown("**Possible causes**")
        for cause in explanation["causes"]:
            st.write(f"- {cause}")
    with detail_col2:
        st.markdown("**Recommended actions**")
        for action in explanation["actions"]:
            st.write(f"- {action}")
        st.markdown("**Rules triggered**")
        for rule in explanation["triggered_rules"]:
            st.write(f"- `{rule['rule_id']}` {rule['fault']}")

    if model_result["class_probabilities"]:
        st.markdown("**Classifier class probabilities**")
        probabilities = pd.DataFrame(
            list(model_result["class_probabilities"].items()), columns=["Fault", "Probability"]
        ).sort_values("Probability", ascending=False)
        figure = go.Figure(go.Bar(
            x=probabilities["Probability"], y=probabilities["Fault"], orientation="h",
            marker_color="#38bdf8", text=probabilities["Probability"].map(lambda v: f"{v:.0%}"),
            textposition="outside",
        ))
        figure.update_layout(title="Model output (not hardcoded)", xaxis_title="Probability", yaxis_title="Fault")
        show_chart(figure, height=340)

    for note in explanation["model_notes"]:
        st.warning(note)

    st.success("Prediction saved to history.")
    if st.button("🧠 Explain this prediction →", width="stretch"):
        navigate_to("6 · Explainable AI")
