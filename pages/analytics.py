"""Data analytics with interactive Plotly charts and CSV exports."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from modules import auth, database
from modules.config import LIVE_SENSOR_FIELDS, SENSOR_SPECS
from modules.data_processing import load_dataset
from modules.ui_helpers import csv_download, empty_state, page_header, show_chart
import numpy as np


def _trend(frame: pd.DataFrame, fields: list[str]) -> go.Figure:
    figure = go.Figure()
    history = frame.iloc[::-1].copy()
    history["timestamp"] = pd.to_datetime(history["timestamp"], errors="coerce")
    for field in fields:
        figure.add_trace(go.Scatter(
            x=history["timestamp"], y=history[field], mode="lines+markers",
            name=SENSOR_SPECS[field]["label"],
            hovertemplate="%{x}<br>" + SENSOR_SPECS[field]["label"] + ": %{y}<extra></extra>",
        ))
    figure.update_layout(title="Sensor trends", xaxis_title="Time", yaxis_title="Reading",
                         hovermode="x unified")
    return figure


def render() -> None:
    page_header(
        "Data Analytics",
        "Interactive trends, prediction distribution, fault frequency, risk levels and alert history",
        "📊",
    )

    today = date.today()
    filter_col1, filter_col2, filter_col3, filter_col4 = st.columns(4)
    with filter_col1:
        start_date = st.date_input("Start date", value=today - timedelta(days=30))
    with filter_col2:
        end_date = st.date_input("End date", value=today)
    with filter_col3:
        source_filter = st.selectbox("Data source", ["ALL", "SIMULATION", "REAL_SENSOR"])
    with filter_col4:
        selected_sensors = st.multiselect(
            "Sensor parameters", LIVE_SENSOR_FIELDS,
            default=["engine_temperature_c", "battery_voltage_v", "engine_rpm", "oil_pressure", "tire_pressure_psi", "brake_temperature_c"],
            format_func=lambda field: SENSOR_SPECS[field]["label"],
        )
    period = st.selectbox("Aggregation period", ["Raw", "Daily", "Weekly", "Monthly"], index=0)

    if start_date > end_date:
        st.error("Start date must be before end date.")
        return

    vehicle_id = auth.current_vehicle_number() if 'auth' in globals() else None
    try:
        from modules import auth as _auth
        vehicle_id = _auth.current_vehicle_number()
    except Exception:
        vehicle_id = None
    readings = database.get_readings(
        limit=10000,
        start=f"{start_date} 00:00:00",
        end=f"{end_date} 23:59:59",
        vehicle_id=vehicle_id,
    )
    if source_filter != "ALL" and not readings.empty:
        readings = readings[readings["source_mode"] == source_filter]

    st.subheader("📈 Sensor trends")
    if readings.empty or not selected_sensors:
        empty_state("No readings match the selected filters. Adjust the date range or start monitoring.")
    else:
        plot_df = readings.copy()
        if period != "Raw":
            plot_df['timestamp'] = pd.to_datetime(plot_df['timestamp'], errors='coerce')
            rule = {'Daily':'D','Weekly':'W','Monthly':'ME'}[period]
            agg_cols = [c for c in selected_sensors if c in plot_df.columns]
            plot_df = plot_df.set_index('timestamp')[agg_cols].resample(rule).mean().dropna(how='all').reset_index()
            # _trend expects timestamp column name used below; adapt
            figure = go.Figure()
            for field in selected_sensors:
                if field not in plot_df.columns: continue
                figure.add_trace(go.Scatter(x=plot_df['timestamp'], y=plot_df[field], mode='lines+markers', name=SENSOR_SPECS[field]['label']))
            figure.update_layout(title=f"Sensor trends ({period.lower()})", xaxis_title="Time", yaxis_title="Reading", hovermode="x unified")
            show_chart(figure, height=380)
        else:
            show_chart(_trend(readings, selected_sensors), height=380)
        if len(selected_sensors) == 1:
            field = selected_sensors[0]
            spec = SENSOR_SPECS[field]
            st.caption(
                f"Thresholds for {spec['label']}: warning at {spec['warning']} {spec['unit']}, "
                f"critical at {spec['critical']} {spec['unit']}."
            )

    st.divider()
    # IDA summary statistics
    st.subheader("Statistical analysis (selected data)")
    if not readings.empty:
        cols = [f for f in selected_sensors if f in readings.columns]
        if cols:
            stats = readings[cols].agg(['mean','median','std','min','max']).T.reset_index().rename(columns={'index':'sensor'})
            stats['sensor'] = stats['sensor'].map(lambda x: SENSOR_SPECS.get(x,{}).get('label',x))
            st.dataframe(stats.round(3), width='stretch', hide_index=True)
            # anomaly detection (simple z-score)
            st.markdown("**Anomaly detection (z-score > 3)**")
            anomalies = []
            for f in cols:
                series = pd.to_numeric(readings[f], errors='coerce')
                mu, sigma = series.mean(), series.std(ddof=0)
                if sigma and not np.isnan(sigma):
                    z = ((series - mu).abs() / sigma)
                    count = int((z > 3).sum())
                    if count:
                        anomalies.append({"Sensor": SENSOR_SPECS.get(f,{}).get('label',f), "Anomaly count": count, "Mean": round(mu,3), "Std": round(sigma,3)})
            if anomalies:
                st.dataframe(pd.DataFrame(anomalies), width='stretch', hide_index=True)
            else:
                st.info("No strong anomalies detected in the selected window (z-score > 3).")
        # correlation heatmap
        st.subheader("Correlation heatmap")
        corr_cols = [f for f in LIVE_SENSOR_FIELDS if f in readings.columns]
        corr = readings[corr_cols].apply(pd.to_numeric, errors='coerce').corr()
        fig = go.Figure(data=go.Heatmap(z=corr.values, x=[SENSOR_SPECS.get(c,{}).get('short',c) for c in corr.columns], y=[SENSOR_SPECS.get(c,{}).get('short',c) for c in corr.index], colorscale='RdBu', zmid=0))
        fig.update_layout(title='Sensor correlation (selected vehicle/window)')
        show_chart(fig, height=420)
    else:
        st.info("No readings available for statistics.")

    st.divider()
    prediction_col, risk_col = st.columns(2)
    predictions = database.get_predictions(limit=5000, vehicle_id=vehicle_id)
    with prediction_col:
        st.subheader("🔍 Breakdown prediction distribution")
        if predictions.empty:
            empty_state("No predictions stored yet.")
        else:
            counts = predictions["primary_fault"].value_counts().reset_index()
            counts.columns = ["Fault", "Count"]
            figure = go.Figure(go.Bar(
                x=counts["Count"], y=counts["Fault"], orientation="h",
                marker_color="#38bdf8",
            ))
            figure.update_layout(title="Predicted faults (stored history)", xaxis_title="Count")
            show_chart(figure, height=340)

    with risk_col:
        st.subheader("⚠️ Risk-level distribution")
        if predictions.empty:
            empty_state("No risk records stored yet.")
        else:
            risk_counts = predictions["risk_level"].value_counts().reset_index()
            risk_counts.columns = ["Risk", "Count"]
            figure = go.Figure(go.Pie(
                labels=risk_counts["Risk"], values=risk_counts["Count"], hole=0.45
            ))
            show_chart(figure, height=340)

    st.divider()
    frequency_col, alert_col = st.columns(2)
    with frequency_col:
        st.subheader("🛠️ Fault frequency in source dataset")
        try:
            dataset = load_dataset()
            fault_counts = dataset["fault_label"].value_counts().reset_index()
            fault_counts.columns = ["Fault", "Records"]
            figure = go.Figure(go.Bar(
                x=fault_counts["Fault"], y=fault_counts["Records"], marker_color="#a78bfa"
            ))
            figure.update_layout(title="Dataset fault labels", xaxis_title="Fault", yaxis_title="Records")
            figure.update_xaxes(tickangle=-30)
            show_chart(figure, height=340)
        except FileNotFoundError:
            empty_state("Source dataset not found.")

    with alert_col:
        st.subheader("🚨 Alert history")
        alerts = database.get_alerts(limit=5000)
        if alerts.empty:
            empty_state("No alerts recorded yet.")
        else:
            alerts["timestamp"] = pd.to_datetime(alerts["timestamp"], errors="coerce")
            alerts["day"] = alerts["timestamp"].dt.date
            daily = alerts.groupby(["day", "severity"]).size().reset_index(name="Count")
            figure = go.Figure()
            for severity in ["CRITICAL", "WARNING", "INFO"]:
                subset = daily[daily["severity"] == severity]
                if subset.empty:
                    continue
                figure.add_trace(go.Bar(
                    x=subset["day"], y=subset["Count"], name=severity,
                    marker_color={"CRITICAL": "#dc2626", "WARNING": "#f59e0b",
                                  "INFO": "#38bdf8"}[severity],
                ))
            figure.update_layout(title="Alerts by day and severity", barmode="stack",
                                 xaxis_title="Date", yaxis_title="Alerts")
            show_chart(figure, height=340)

    st.divider()
    st.subheader("⬇️ Data export")
    export_col1, export_col2, export_col3 = st.columns(3)
    with export_col1:
        csv_download(readings, "sensor_readings.csv", "⬇️ Sensor readings CSV")
    with export_col2:
        csv_download(predictions, "predictions.csv", "⬇️ Predictions CSV")
    with export_col3:
        csv_download(database.get_alerts(limit=5000), "alerts.csv", "⬇️ Alerts CSV")
