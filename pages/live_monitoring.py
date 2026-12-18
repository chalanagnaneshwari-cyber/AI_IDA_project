"""Live monitoring with simulation and future OBD-II sensor modes."""

from __future__ import annotations

import time

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from modules import alert_manager, auth, database, notifier, prediction_model
from modules.config import (
    LIVE_SENSOR_FIELDS,
    REAL_MODE,
    SENSOR_SPECS,
    SIMULATION_MODE,
    VEHICLE_ID,
    format_value,
    sensor_status,
)
from modules.explanation_engine import build_explanation
from modules.obd_connector import ObdIiSensorSource, SimulatedSensorSource, source_label
from modules.rule_engine import forward_chain
from modules.sensor_simulator import SCENARIOS
from modules.ui_helpers import (
    data_source_banner,
    empty_state,
    navigate_to,
    page_header,
    severity_badge,
    show_chart,
)

SOURCE_OPTIONS = {
    "Simulation (SIMULATED DATA)": SIMULATION_MODE,
    "OBD-II adapter (REAL SENSOR)": REAL_MODE,
}


def _user_vehicle_id() -> str:
    """Use the car number saved by the user; fall back to the demo tag."""
    return auth.current_vehicle_number() or VEHICLE_ID


def _current_user_id() -> int | None:
    user = auth.current_user()
    return int(user["id"]) if user else None


def _new_simulator() -> SimulatedSensorSource:
    return SimulatedSensorSource(scenario="normal", vehicle_id=_user_vehicle_id())


def _ensure_source() -> None:
    if "source_kind" not in st.session_state:
        st.session_state["source_kind"] = SIMULATION_MODE
    if "sensor_source" not in st.session_state:
        st.session_state["sensor_source"] = _new_simulator()
    for key, default in {
        "monitoring_active": False,
        "monitoring_session_id": None,
        "last_step_time": 0.0,
        "readings_per_second": 1.0,
        "current_reading": None,
        "previous_reading": None,
        "latest_alerts": [],
        "latest_explanation": None,
    }.items():
        st.session_state.setdefault(key, default)


def _stop_session() -> None:
    session_id = st.session_state.get("monitoring_session_id")
    if session_id is not None:
        database.stop_session(int(session_id))
        user = auth.current_user()
        if user:
            vehicle = auth.current_vehicle() or {}
            database.create_trip_summary(
                int(session_id), user["id"], vehicle.get("id"),
                vehicle.get("vehicle_number"),
            )
    st.session_state["monitoring_session_id"] = None
    st.session_state["monitoring_active"] = False


def _perform_step(source) -> None:
    reading = source.read()
    if not reading:
        return
    # Saved car details always win over the simulator's / OBD's default tag.
    reading["vehicle_id"] = auth.current_vehicle_number() or reading.get("vehicle_id") or VEHICLE_ID
    previous = st.session_state.get("current_reading")
    session_id = st.session_state.get("monitoring_session_id")
    if session_id is not None:
        reading["session_id"] = int(session_id)
    database.insert_reading(reading)
    st.session_state["previous_reading"] = previous
    st.session_state["current_reading"] = reading

    alert_result = alert_manager.evaluate_alerts(reading, reading.get("source_mode", SIMULATION_MODE), vehicle_id=reading.get("vehicle_id"))
    st.session_state["latest_alerts"] = alert_result["alerts"]

    user = auth.current_user()
    if user:
        for item in alert_result["alerts"]:
            if item.get("created_new"):
                notifier.notify_alert(
                    item,
                    user["id"],
                    auth.vehicle_label(auth.current_vehicle()),
                )

    core_fields = [
        f for f in ("engine_temperature_c", "battery_voltage_v", "engine_rpm",
                    "oil_pressure", "vibration_level") if f in LIVE_SENSOR_FIELDS
    ]
    if all(reading.get(field) is not None for field in core_fields):
        model_result = prediction_model.predict(reading)
        rules = forward_chain(reading)
        explanation = build_explanation(reading, model_result=model_result, rule_result=rules)
        st.session_state["latest_explanation"] = explanation
        database.insert_prediction({
            "timestamp": reading["timestamp"],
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
    else:
        st.session_state["latest_explanation"] = None


def _trend_frame(limit: int = 30) -> pd.DataFrame:
    frame = database.get_readings(limit=limit).iloc[::-1]
    return frame


def render() -> None:
    page_header(
        "Live Vehicle Monitoring",
        "Stateful sensor simulation, OBD-II interface and automatic alerting",
        "📡",
    )
    _ensure_source()
    source = st.session_state["sensor_source"]

    # If the user saved or changed their car while a source was already active,
    # make the next reading carry the new number.
    if source.mode == SIMULATION_MODE and getattr(source, "simulator", None) is not None:
        source.simulator.vehicle_id = _user_vehicle_id()
    if auth.current_vehicle_number():
        st.caption(f"🚙 Readings will be tagged with your vehicle: **{_user_vehicle_id()}**")

    selected_label = st.selectbox(
        "Data source",
        list(SOURCE_OPTIONS),
        index=0 if st.session_state["source_kind"] == SIMULATION_MODE else 1,
        help="Simulation generates local data. OBD-II reads a real adapter when one is connected.",
    )
    selected_mode = SOURCE_OPTIONS[selected_label]

    if selected_mode != st.session_state["source_kind"]:
        _stop_session()
        if selected_mode == SIMULATION_MODE:
            st.session_state["sensor_source"] = _new_simulator()
        else:
            st.session_state["sensor_source"] = ObdIiSensorSource()
        st.session_state["source_kind"] = selected_mode
        st.session_state["current_reading"] = None
        st.session_state["latest_explanation"] = None
        source = st.session_state["sensor_source"]
        st.rerun()

    st.subheader("🔌 Source configuration")
    if selected_mode == SIMULATION_MODE:
        pill_col, speed_col = st.columns([2, 1])
        with pill_col:
            scenario = st.selectbox(
                "Simulation scenario",
                list(SCENARIOS),
                format_func=lambda key: SCENARIOS[key]["label"],
                key="simulation_scenario",
            )
            if getattr(source.simulator, "scenario", None) != scenario:
                source.set_scenario(scenario)
        with speed_col:
            default_speed = float(st.session_state.get("readings_per_second", 1.0))
            speed = st.slider("Readings / second", 0.5, 5.0, default_speed, 0.5)
            st.session_state["readings_per_second"] = speed
        interval = int(st.session_state.get("sensor_update_interval", 2))
        st.caption(f"Sensor update interval preference: {interval}s (used by monitoring loop).")
        if st.button("🔗 Connect simulator" if not source.is_connected() else "✅ Simulator connected",
                     disabled=source.is_connected()):
            source.connect()
            st.success("Simulation source connected. Readings are synthetic.")
            st.rerun()
    else:
        conn_type = st.radio(
            "Connection type",
            ["USB / Bluetooth (serial port)", "Wi‑Fi (ELM327 TCP/IP)"],
            horizontal=True,
            key="obd_connection_type",
        )
        port = None
        baudrate = None
        if conn_type == "USB / Bluetooth (serial port)":
            port = st.text_input(
                "Serial / COM port (leave empty for auto-detect)",
                placeholder="COM3 (Windows) or /dev/ttyUSB0 / /dev/rfcomm0 (Linux)",
                key="obd_serial_port",
            ).strip() or None
            baudrate = st.number_input("Baud rate (optional, 0 = auto)", 0, 1000000, 0, 1000,
                                       key="obd_baudrate")
        else:
            host = st.text_input("Wi‑Fi adapter IP/host", value="192.168.0.10", key="obd_wifi_host").strip()
            tcp_port = st.number_input("Wi‑Fi adapter port", 1, 65535, 35000, key="obd_wifi_port")
            port = f"{host}:{int(tcp_port)}" if host else None
            st.caption("Common ELM327 Wi‑Fi adapters use TCP port 35000 (e.g. 192.168.0.10:35000).")
        connected = source.is_connected()
        status_col, button_col = st.columns([3, 1])
        with status_col:
            st.info(f"**Connection status:** {source.status()}")
        with button_col:
            if st.button("🔌 Connect adapter", disabled=connected):
                source.port = port
                source.baudrate = int(baudrate) if baudrate else None
                if source.connect():
                    st.success("Connected to a real OBD-II adapter.")
                else:
                    st.error(source.last_error or "Connection failed.")
                st.rerun()
            if st.button("❌ Disconnect", disabled=not connected):
                _stop_session()
                source.disconnect()
                st.rerun()
        st.caption(
            "USB/Bluetooth uses a serial/COM port. Wi‑Fi uses the adapter's IP and TCP port. "
            "Standard OBD-II PIDs do not provide oil pressure or vibration. "
            f"Unavailable fields: {', '.join(source.unsupported_sensors())}. "
            "They stay empty instead of being invented."
        )

    data_source_banner(source.mode, source.is_connected())
    st.divider()

    st.subheader("🎛️ Monitoring controls")
    start_col, pause_col, stop_col, step_col = st.columns(4)
    active = bool(st.session_state["monitoring_active"])
    with start_col:
        if st.button("▶ Start", type="primary", disabled=active or not source.is_connected()):
            st.session_state["monitoring_session_id"] = database.start_session(
                source.mode, source.name,
                f"scenario={getattr(source.simulator, 'scenario', 'obd')}",
                user_id=_current_user_id(),
            )
            st.session_state["monitoring_active"] = True
            st.session_state["last_step_time"] = 0.0
            st.rerun()
    with pause_col:
        if st.button("⏸ Pause", disabled=not active):
            st.session_state["monitoring_active"] = False
            st.rerun()
    with stop_col:
        if st.button("⏹ Stop", disabled=not (active or st.session_state.get("monitoring_session_id"))):
            _stop_session()
            st.rerun()
    with step_col:
        if st.button("↻ Single reading", disabled=not source.is_connected()):
            if st.session_state["monitoring_session_id"] is None:
                st.session_state["monitoring_session_id"] = database.start_session(
                    source.mode, source.name, "manual single reading",
                    user_id=_current_user_id(),
                )
            _perform_step(source)
            st.rerun()

    status_text = "🟢 RUNNING" if active else "🟡 PAUSED / IDLE"
    st.markdown(f"**Session status:** {status_text} · **Source:** {source_label(source)}")
    if active:
        st.progress(min(1.0, (time.time() - st.session_state["last_step_time"]) * st.session_state.get("readings_per_second", 1.0)))

    st.divider()
    reading = st.session_state.get("current_reading")
    if reading is None:
        empty_state("Start monitoring or generate a single reading to see live values.")
    else:
        st.subheader("📊 Latest sensor readings")
        columns = st.columns(4)
        previous = st.session_state.get("previous_reading") or {}
        for index, field in enumerate(LIVE_SENSOR_FIELDS):
            spec = SENSOR_SPECS[field]
            with columns[index % 4]:
                status = sensor_status(field, reading.get(field))
                delta = None
                if previous.get(field) is not None and reading.get(field) is not None:
                    delta = f"{float(reading[field]) - float(previous[field]):+.1f}"
                normal = spec.get("normal")
                normal_txt = f"Normal: {normal[0]}-{normal[1]} {spec.get('unit','')}" if normal else ""
                st.metric(
                    f"{spec.get('icon','')} {spec['short']}",
                    format_value(field, reading.get(field)),
                    delta=delta,
                    help=f"Status: {status}. {normal_txt}. Warning: {spec.get('warning')} Critical: {spec.get('critical')}",
                )

        alerts = st.session_state.get("latest_alerts") or []
        if alerts:
            st.subheader("🚨 Alerts from this reading")
            for item in alerts:
                st.markdown(
                    f'<div class="card alert-{item["severity"].lower()}">'
                    f'{severity_badge(item["severity"])} <b>{item["sensor"]}</b><br>{item["message"]}'
                    f'</div>', unsafe_allow_html=True,
                )

        explanation = st.session_state.get("latest_explanation")
        if explanation:
            st.subheader("🤖 Live AI assessment")
            st.write(
                f"**Possible fault:** {explanation['primary_fault']} · "
                f"**Risk:** {explanation['risk_level']} · "
                f"**Confidence:** {explanation['confidence']:.0%}"
            )
            if st.button("Open explanation →"):
                st.session_state["selected_prediction_id"] = None
                navigate_to("6 · Explainable AI")

    st.divider()
    frame = _trend_frame(30)
    if len(frame) > 1:
        figure = go.Figure()
        for field in ["engine_temperature_c", "coolant_temperature_c", "battery_voltage_v",
                      "oil_pressure", "vibration_level"]:
            figure.add_trace(go.Scatter(
                y=frame[field], mode="lines", name=SENSOR_SPECS[field]["short"]
            ))
        figure.update_layout(title="Recent monitoring history", xaxis_title="Reading", yaxis_title="Value")
        show_chart(figure, height=340)
        st.dataframe(frame.head(10), width="stretch", hide_index=True)
    else:
        empty_state("Trends appear after a few readings.")

    # Auto-refresh loop. Sleeping between reruns gives Streamlit time to
    # process Start/Pause/Stop clicks instead of blocking in one long loop.
    if active and source.is_connected():
        interval = max(0.3, 1.0 / float(st.session_state["readings_per_second"]))
        if time.time() - st.session_state["last_step_time"] >= interval:
            _perform_step(source)
            st.session_state["last_step_time"] = time.time()
        time.sleep(interval)
        st.rerun()
