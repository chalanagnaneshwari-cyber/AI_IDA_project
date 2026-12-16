import streamlit as st
import pandas as pd
import joblib
import os
import sys

# ==========================================
# PROJECT PATH
# ==========================================

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Allow importing files from the src folder
SRC_PATH = os.path.join(BASE_DIR, "src")
sys.path.append(SRC_PATH)

from knowledge_base import diagnose_vehicle


# ==========================================
# PAGE SETTINGS
# ==========================================

st.set_page_config(
    page_title="Car Breakdown Assistant",
    page_icon="🚗",
    layout="wide"
)

st.title("🚗 Explainable Car Breakdown Assistant")
st.write(
    "Enter your vehicle and sensor details to predict possible "
    "breakdown risks and understand the reasons behind the result."
)

# Navigation
page = st.radio(
    "Select a Page",
    ["🚗 Vehicle Diagnosis", "📊 Data Analytics Dashboard"],
    horizontal=True
)


# ==========================================
# LOAD AI MODEL
# ==========================================

model_path = os.path.join(
    BASE_DIR,
    "app",
    "car_breakdown_model.pkl"
)

model = joblib.load(model_path)


# ==========================================
# USER INPUT
# ==========================================

st.subheader("🔧 Vehicle Information")

col1, col2 = st.columns(2)

with col1:
    vehicle_age = st.number_input(
        "Vehicle Age (Years)",
        min_value=0,
        max_value=30,
        value=5
    )

    mileage = st.number_input(
        "Mileage (KM)",
        min_value=0,
        max_value=500000,
        value=50000
    )

    ambient_temperature = st.number_input(
        "Ambient Temperature (°C)",
        min_value=0.0,
        max_value=60.0,
        value=30.0
    )

    engine_temperature = st.number_input(
        "Engine Temperature (°C)",
        min_value=0.0,
        max_value=200.0,
        value=90.0
    )


with col2:
    battery_voltage = st.number_input(
        "Battery Voltage (V)",
        min_value=0.0,
        max_value=20.0,
        value=12.5
    )

    engine_rpm = st.number_input(
        "Engine RPM",
        min_value=0,
        max_value=10000,
        value=2000
    )

    oil_pressure = st.number_input(
        "Oil Pressure",
        min_value=0.0,
        max_value=100.0,
        value=40.0
    )

    vibration_level = st.number_input(
        "Vibration Level",
        min_value=0.0,
        max_value=20.0,
        value=2.0
    )


# ==========================================
# ANALYSE BUTTON
# ==========================================

if st.button("🔍 Analyse Vehicle", use_container_width=True):

    # Prepare input for AI model
    vehicle_data = {
        "vehicle_age_years": vehicle_age,
        "mileage_km": mileage,
        "ambient_temperature_c": ambient_temperature,
        "engine_temperature_c": engine_temperature,
        "battery_voltage_v": battery_voltage,
        "engine_rpm": engine_rpm,
        "oil_pressure": oil_pressure,
        "vibration_level": vibration_level
    }

    features = [
        "vehicle_age_years",
        "mileage_km",
        "ambient_temperature_c",
        "engine_temperature_c",
        "battery_voltage_v",
        "engine_rpm",
        "oil_pressure",
        "vibration_level"
    ]

    input_df = pd.DataFrame([vehicle_data])[features]

    # AI Prediction
    prediction = model.predict(input_df)[0]
    probability = model.predict_proba(input_df)[0][1] * 100

    # Display prediction
    # ==========================================
# VEHICLE HEALTH STATUS AND AI PREDICTION
# ==========================================

st.divider()
st.subheader("🚗 Vehicle Health Status")

# Decide health status based on breakdown probability
if probability < 30:
    health_status = "HEALTHY"
    status_message = "🟢 Vehicle is operating within a normal range."
    st.success(f"🟢 {health_status}")
    st.success(status_message)

elif probability < 60:
    health_status = "WARNING"
    status_message = "🟡 Some vehicle parameters need attention."
    st.warning(f"🟡 {health_status}")
    st.warning(status_message)

else:
    health_status = "CRITICAL"
    status_message = "🔴 High breakdown risk detected. Immediate inspection is recommended."
    st.error(f"🔴 {health_status}")
    st.error(status_message)


# AI prediction result
st.subheader("🤖 AI Prediction")

if prediction == 1:
    st.error("🚨 Breakdown Risk Detected")
else:
    st.success("🟢 No Immediate Breakdown Risk")

st.metric(
    "Breakdown Probability",
    f"{probability:.2f}%"
)

# ==========================================
# SENSOR ALERTS
# ==========================================

st.subheader("🚨 Sensor Alerts")

alerts = []

if engine_temperature > 110:
    alerts.append("🔴 Engine temperature is critically high!")

if battery_voltage < 11.7:
    alerts.append("🟡 Battery voltage is low.")

if oil_pressure < 25:
    alerts.append("🔴 Oil pressure is critically low!")

if vibration_level > 5:
    alerts.append("🟡 Abnormal engine vibration detected.")

if alerts:
    for alert in alerts:
        st.warning(alert)
else:
    st.success("🟢 All monitored sensor values are within the normal range.")

    # Knowledge-based reasoning
    diagnoses = diagnose_vehicle(
        engine_temperature=engine_temperature,
        battery_voltage=battery_voltage,
        oil_pressure=oil_pressure,
        vibration_level=vibration_level,
        vehicle_age=vehicle_age,
        mileage=mileage
    )

    # Explainable diagnosis
    st.divider()
    st.subheader("🧠 Explainable Diagnosis")

    for item in diagnoses:
        with st.expander(f"🔧 {item['problem']}", expanded=True):
            st.write("**Symptoms:**", item["symptoms"])
            st.write("**Reason:**", item["reason"])
            st.write("**Recommendation:**", item["recommendation"])


# ==========================================
# FOOTER
# ==========================================

st.divider()
st.caption(
    "Academic Prototype | Uses Random Forest and Knowledge-Based Reasoning"
)