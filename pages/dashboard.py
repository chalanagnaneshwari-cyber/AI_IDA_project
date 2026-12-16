"""Home dashboard: status overview for the latest monitoring data."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from modules import alert_manager, auth, database
from modules.config import LIVE_SENSOR_FIELDS, SENSOR_SPECS, SIMULATION_MODE, format_value, sensor_status
from modules.data_processing import issue_count, overall_health
from modules.ui_helpers import (
    data_source_banner,
    empty_state,
    navigate_to,
    page_header,
    risk_badge,
    severity_badge,
    show_chart,
)


def _latest_reading(vehicle_id: str | None = None) -> dict | None:
    frame = database.get_readings(limit=1, vehicle_id=vehicle_id)
    if not frame.empty:
        return frame.iloc[0].to_dict()
    reading = st.session_state.get("current_reading")
    if reading and (not vehicle_id or reading.get('vehicle_id') == vehicle_id):
        return reading
    return reading


def _trend_chart(frame: pd.DataFrame, fields: list[str], title: str) -> go.Figure:
    figure = go.Figure()
    history = frame.iloc[::-1]
    for field in fields:
        spec = SENSOR_SPECS[field]
        figure.add_trace(go.Scatter(
            y=history[field], mode="lines+markers", name=spec["short"],
            line=dict(width=2), hovertemplate=f"{spec['label']}: %{{y}} {spec['unit']}<extra></extra>",
        ))
    figure.update_layout(title=title, xaxis_title="Reading (oldest → newest)", yaxis_title="Value")
    return figure


def render() -> None:
    page_header(
        "Explainable Car Breakdown System",
        "Live monitoring simulation · AI fault prediction · transparent explanations · academic prototype",
        "🚗",
    )
    vehicle = auth.current_vehicle()
    if vehicle:
        st.caption(f"🚙 Your vehicle: **{auth.vehicle_label(vehicle)}**")

    source = st.session_state.get("sensor_source")
    connected = bool(source and source.is_connected())
    mode = source.mode if source else SIMULATION_MODE
    data_source_banner(mode, connected)

    if not connected:
        st.warning("Monitoring is not running. Start a session on the Live Monitoring page.")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("▶ Go to Live Monitoring", width="stretch", type="primary"):
                navigate_to("4 · Live Monitoring")
        with col2:
            if st.button("🔍 Run a one-off prediction", width="stretch"):
                navigate_to("5 · AI Breakdown Prediction")
        st.divider()

    vehicle_id = auth.current_vehicle_number()
    reading = _latest_reading(vehicle_id)
    if reading is None:
        empty_state("No sensor readings stored yet. Start the simulator to populate the dashboard.")
        return

    predictions = database.get_predictions(limit=1, vehicle_id=vehicle_id)
    latest_prediction = predictions.iloc[0].to_dict() if not predictions.empty else {}
    probability = latest_prediction.get("breakdown_probability")
    risk = str(latest_prediction.get("risk_level") or ("HEALTHY" if probability is None else "HEALTHY"))
    health = overall_health(reading, probability)
    alerts = alert_manager.alert_summary(vehicle_id=vehicle_id)
    issues = issue_count(reading)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.metric("🩺 Vehicle health", f"{health:.1f}%", help="Blend of sensor thresholds and model probability")
    with k2:
        st.markdown(risk_badge(risk), unsafe_allow_html=True)
        st.metric("⚠️ Breakdown risk", risk)
    with k3:
        st.metric("🔧 Detected issues", issues)
    with k4:
        st.metric("🚨 Active alerts", alerts["active"])

    st.markdown(
        f"<div class='small'>Last monitoring update: <b>{reading.get('timestamp', 'unknown')}</b> "
        f"· Data source: <b>{'SIMULATED' if reading.get('source_mode') == SIMULATION_MODE else 'REAL SENSOR'}</b> "
        f"· Live status: <b>{'ACTIVE' if connected else 'IDLE'}</b></div>",
        unsafe_allow_html=True,
    )
    st.divider()

    gauge_col, sensor_col = st.columns([1, 3], gap="large")
    with gauge_col:
        color = "#16a34a" if health >= 75 else ("#f59e0b" if health >= 45 else "#dc2626")
        gauge = go.Figure(go.Indicator(
            mode="gauge+number", value=health,
            number={"suffix": "%", "font": {"size": 38}},
            title={"text": "Overall vehicle health"},
            gauge={
                "axis": {"range": [0, 100]},
                "bar": {"color": color},
                "steps": [
                    {"range": [0, 45], "color": "#7f1d1d"},
                    {"range": [45, 75], "color": "#78350f"},
                    {"range": [75, 100], "color": "#14532d"},
                ],
                "threshold": {"line": {"color": "white", "width": 3}, "value": 75},
            },
        ))
        gauge.update_layout(height=300, margin=dict(l=20, r=20, t=50, b=20))
        show_chart(gauge, height=300)

    with sensor_col:
        st.subheader("📡 Monitored parameters")
        columns = st.columns(4)
        for index, field in enumerate(LIVE_SENSOR_FIELDS):
            with columns[index % 4]:
                status = sensor_status(field, reading.get(field))
                delta = {"HEALTHY": "🟢 Normal", "WARNING": "🟡 Warning", "CRITICAL": "🔴 Critical"}.get(status, "Unknown")
                st.metric(
                    f"{SENSOR_SPECS[field]['icon']} {SENSOR_SPECS[field]['short']}",
                    format_value(field, reading.get(field)),
                    delta=delta,
                )
        if reading.get("coolant_level"):
            st.caption(f"💧 Coolant level reported: **{reading['coolant_level']}**")

    st.divider()
    history_frame = database.get_readings(limit=40, vehicle_id=vehicle_id).iloc[::-1]
    if len(history_frame) > 1:
        chart_col1, chart_col2 = st.columns(2)
        with chart_col1:
            show_chart(_trend_chart(history_frame, ["engine_temperature_c", "coolant_temperature_c"],
                                    "Temperature trends (°C)"))
        with chart_col2:
            show_chart(_trend_chart(history_frame, ["battery_voltage_v", "oil_pressure"],
                                    "Battery voltage & oil pressure"))
    else:
        empty_state("Collect at least two readings to see trends.")

    st.divider()
    alert_col, prediction_col = st.columns([1, 1])
    with alert_col:
        st.subheader("🚨 Recent alerts")
        active = database.get_active_alerts(vehicle_id=vehicle_id).head(5)
        if active.empty:
            st.success("🟢 No active alerts.")
        else:
            for _, row in active.iterrows():
                st.markdown(
                    f'<div class="card alert-{str(row["severity"]).lower()}">'
                    f'{severity_badge(row["severity"])} <b>{row["sensor"]}</b><br>'
                    f'{row["message"]}<br><span class="small">{row["timestamp"]} · '
                    f'{row["value"]} · seen {row["occurrences"]}×</span></div>',
                    unsafe_allow_html=True,
                )
            if st.button("Manage alerts →", width="stretch"):
                navigate_to("9 · Alerts & Notifications")

    with prediction_col:
        st.subheader("🤖 Latest AI assessment")
        if not latest_prediction:
            empty_state("No prediction recorded yet. Run the AI prediction page.")
        else:
            probability_value = latest_prediction.get("breakdown_probability")
            probability_text = (
                f"{float(probability_value):.1f}%"
                if pd.notna(probability_value) else "n/a"
            )
            st.markdown(
                f'<div class="card">{risk_badge(str(latest_prediction.get("risk_level", "HEALTHY")))}'
                f'<h3>{latest_prediction.get("primary_fault", "Unknown")}</h3>'
                f'<span class="small">Confidence: {float(latest_prediction.get("confidence") or 0):.0%} · '
                f'Model breakdown probability: {probability_text}</span></div>',
                unsafe_allow_html=True,
            )
            if st.button("View explanation →", width="stretch"):
                navigate_to("6 · Explainable AI")

    st.divider()
    st.subheader("Component-wise health")
    # compute per-component score from current reading
    comp_scores = {}
    for field in LIVE_SENSOR_FIELDS:
        status = sensor_status(field, reading.get(field))
        spec = SENSOR_SPECS[field]
        comp = spec.get("component", "Other")
        score = 100 if status == "HEALTHY" else (60 if status == "WARNING" else 20)
        comp_scores.setdefault(comp, []).append(score)
    comp_rows = [{"Component": c, "Health %": round(sum(v)/len(v),1), "Sensors": len(v)} for c,v in comp_scores.items()]
    if comp_rows:
        hc = st.columns(min(4, len(comp_rows)))
        for i,row in enumerate(comp_rows):
            with hc[i % len(hc)]:
                st.metric(row["Component"], f"{row['Health %']}%")
        low = [r for r in comp_rows if r["Health %"] < 75]
        if low:
            st.warning("Health decreased for: " + ", ".join([f"{r['Component']} ({r['Health %']}%)" for r in low]) + ". Check related sensors and alerts for causes.")

    st.caption(
        "Academic prototype. Simulated readings are never presented as real vehicle measurements. "
        "Predictions are evidence-based hypotheses, not confirmed mechanical failures."
    )
