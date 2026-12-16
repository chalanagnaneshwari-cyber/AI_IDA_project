import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import os
import sys
import joblib

# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="Explainable Car Breakdown Monitor",
    page_icon="🚗",
    layout="wide"
)

st.markdown("""
<style>

    /* Main background */
    .stApp {
        background-color: #071a2d;
        color: white;
    }

    /* Main headings */
    h1, h2, h3 {
        color: #f5f7fa;
    }

    /* Metric cards */
    [data-testid="stMetric"] {
        background-color: #0c2b46;
        border: 1px solid #1f5f8b;
        padding: 15px;
        border-radius: 10px;
    }

    /* Metric label */
    [data-testid="stMetricLabel"] {
        color: #b8d8f3;
    }

    /* Metric value */
    [data-testid="stMetricValue"] {
        color: #ffffff;
    }

    /* Expander cards */
    .streamlit-expanderHeader {
        background-color: #0c2b46;
        border-radius: 8px;
        color: white;
    }

    /* Horizontal line */
    hr {
        border-color: #1f5f8b;
    }

</style>
""", unsafe_allow_html=True)

# ==========================================
# PATH SETUP
# ==========================================

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Connect dashboard to the src folder
sys.path.append(os.path.join(BASE_DIR, "src"))

# Import our new AI and monitoring modules
from live_monitor import generate_sensor_reading
from history_manager import save_reading, load_history
from ai_reasoning import forward_chaining, backward_chaining

SRC_PATH = os.path.join(BASE_DIR, "src")
sys.path.append(SRC_PATH)

from knowledge_base import diagnose_vehicle


# ==========================================
# LOAD DATA AND AI MODEL
# ==========================================

data_path = os.path.join(
    BASE_DIR,
    "data",
    "explainable_car_breakdown_dataset.csv"
)

model_path = os.path.join(
    BASE_DIR,
    "app",
    "car_breakdown_model.pkl"
)

if not os.path.exists(data_path):
    st.error(f"Dataset not found: {data_path}")
    st.stop()

df = pd.read_csv(data_path)

if not os.path.exists(model_path):
    st.error("AI model not found. Please run train_model.py first.")
    st.stop()

model = joblib.load(model_path)


# ==========================================
# HEADER
# ==========================================

header_col1, header_col2 = st.columns([3, 1])

with header_col1:

    st.title("🚗 Explainable Car Breakdown Monitor")

    st.caption(
         "Real-time Monitoring Simulation  |  Intelligent Data Analysis  |  "
            "Artificial Intelligence | AI Reasoning"
    )

    st.markdown(
        "> **“A smart car doesn't just report a problem — it helps you "
        "understand it before the breakdown happens.”** 💡"
    )

with header_col2:

    car_image_path = os.path.join(
        BASE_DIR,
        "images",
        "car.png"
    )

    if os.path.exists(car_image_path):
        st.image(car_image_path, width=300)

st.divider()

# ==========================================
# ONE-CAR REAL-TIME MONITORING
# ==========================================

st.subheader("🚗 One-Car Health Monitoring")

st.caption(
    "Real-Time Sensor Data Simulation | "
    "AI Fault Diagnosis | History Storage"
)

# Car information
car_col1, car_col2, car_col3 = st.columns(3)

with car_col1:
    st.metric("🚗 Car ID", "KA01-DEMO-2026")

with car_col2:
    st.metric("📡 Monitoring", "READY")

with car_col3:
    st.metric("💾 History", "Enabled")


# Button to generate a new reading
if st.button("▶ Generate New Sensor Reading", type="primary"):

    reading = generate_sensor_reading()

    # Save every reading as history
    save_reading(reading)

    # Keep the latest reading on screen
    st.session_state["current_reading"] = reading

    st.success("✅ New sensor reading generated and saved!")


# Show the latest reading
if "current_reading" not in st.session_state:

    st.info("👆 Click 'Generate New Sensor Reading' to start monitoring.")

else:

    current_vehicle = st.session_state["current_reading"]

    st.markdown("### 📡 Current Live Sensor Values")

    s1, s2, s3, s4, s5 = st.columns(5)

    with s1:
        st.metric(
            "🌡️ Temperature",
            f"{current_vehicle['engine_temperature_c']} °C"
        )

    with s2:
        st.metric(
            "🔋 Battery",
            f"{current_vehicle['battery_voltage_v']} V"
        )

    with s3:
        st.metric(
            "⚙️ RPM",
            f"{current_vehicle['engine_rpm']}"
        )

    with s4:
        st.metric(
            "🛢️ Oil Pressure",
            f"{current_vehicle['oil_pressure']}"
        )

    with s5:
        st.metric(
            "📳 Vibration",
            f"{current_vehicle['vibration_level']}"
        )


    # ==========================================
    # FORWARD CHAINING
    # ==========================================

    st.markdown("---")

    st.subheader("🧠 AI Diagnosis – Forward Chaining")

    st.caption(
        "Starts with live sensor facts and applies "
        "knowledge-base rules to identify faults."
    )

    diagnoses = forward_chaining(current_vehicle)

    for diagnosis in diagnoses:

        if diagnosis["problem"] == "No Major Fault Detected":

            st.success(
                f"🟢 **{diagnosis['problem']}**\n\n"
                f"**Evidence:** {diagnosis['evidence']}\n\n"
                f"**Recommendation:** {diagnosis['recommendation']}"
            )

        else:

            st.warning(
                f"⚠️ **Possible Problem: {diagnosis['problem']}**\n\n"
                f"**Evidence:** {diagnosis['evidence']}\n\n"
                f"**Reason:** {diagnosis['reason']}\n\n"
                f"**Recommendation:** {diagnosis['recommendation']}"
            )


    # ==========================================
    # BACKWARD CHAINING
    # ==========================================

    st.markdown("---")

    st.subheader("🔍 AI Diagnosis – Backward Chaining")

    st.caption(
        "Starts with a suspected problem and checks "
        "the sensor evidence to confirm it."
    )

    diagnostic_goal = st.selectbox(
        "Select a suspected fault to verify:",
        [
            "Engine Overheating",
            "Low Battery",
            "Low Oil Pressure",
            "Abnormal Vibration"
        ],
        key="backward_goal"
    )

    backward_result = backward_chaining(
        current_vehicle,
        diagnostic_goal
    )

    if backward_result["confirmed"]:

        st.success(
            f"✅ **Goal Confirmed: {diagnostic_goal}**\n\n"
            f"{backward_result['message']}"
        )

    else:

        st.info(
            f"❌ **Goal Not Confirmed: {diagnostic_goal}**\n\n"
            f"{backward_result['message']}"
        )

# Display monitored car information
car_col1, car_col2, car_col3 = st.columns(3)

with car_col1:
    st.metric("🚗 Car ID", "KA01-DEMO-2026")

with car_col2:
    st.metric("📡 Monitoring Status", "ACTIVE")

with car_col3:
    st.metric("💾 Data Storage", "History Enabled")


# Generate a new sensor reading
if st.button(
    "▶ Generate New Sensor Reading",
    type="primary",
    key="generate_live_sensor_reading"
):

    # Generate new data for the same car
    reading = generate_sensor_reading()

    # Save the reading permanently
    save_reading(reading)

    # Store current reading in Streamlit session
    st.session_state["current_reading"] = reading

    st.success("✅ New sensor reading received and saved successfully!")


# Load the latest reading
if "current_reading" not in st.session_state:

    st.info(
        "👆 Click 'Generate New Sensor Reading' "
        "to start monitoring the car."
    )

else:

    vehicle = st.session_state["current_reading"]

    # Display live sensor values
    st.markdown("### 📡 Current Sensor Readings")

    c1, c2, c3, c4, c5 = st.columns(5)

    with c1:
        st.metric(
            "🌡️ Temperature",
            f"{vehicle['engine_temperature_c']} °C"
        )

    with c2:
        st.metric(
            "🔋 Battery",
            f"{vehicle['battery_voltage_v']} V"
        )

    with c3:
        st.metric(
            "⚙️ Engine RPM",
            f"{vehicle['engine_rpm']}"
        )

    with c4:
        st.metric(
            "🛢️ Oil Pressure",
            f"{vehicle['oil_pressure']}"
        )

    with c5:
        st.metric(
            "📳 Vibration",
            f"{vehicle['vibration_level']}"
        )


    # ==========================================
    # FORWARD CHAINING
    # ==========================================

    st.divider()

    st.subheader("🧠 AI Diagnosis – Forward Chaining")

    st.caption(
        "Starts with current sensor facts and applies "
        "knowledge-base rules to identify possible faults."
    )

    diagnoses = forward_chaining(vehicle)

    for diagnosis in diagnoses:

        if diagnosis["problem"] == "No Major Fault Detected":

            st.success(
                f"🟢 **{diagnosis['problem']}**\n\n"
                f"**Evidence:** {diagnosis['evidence']}\n\n"
                f"**Recommendation:** {diagnosis['recommendation']}"
            )

        else:

            st.warning(
                f"⚠️ **Possible Problem: {diagnosis['problem']}**\n\n"
                f"**Evidence:** {diagnosis['evidence']}\n\n"
                f"**Reason:** {diagnosis['reason']}\n\n"
                f"**Recommendation:** {diagnosis['recommendation']}"
            )


    # ==========================================
    # BACKWARD CHAINING
    # ==========================================

    st.divider()

    st.subheader("🔍 AI Diagnosis – Backward Chaining")

    st.caption(
        "Starts with a suspected fault and checks "
        "whether the current sensor evidence confirms it."
    )

    diagnostic_goal = st.selectbox(
        "Select a suspected fault to verify:",
        [
            "Engine Overheating",
            "Low Battery",
            "Low Oil Pressure",
            "Abnormal Vibration"
        ]
    )

    backward_result = backward_chaining(
        vehicle,
        diagnostic_goal
    )

    if backward_result["confirmed"]:

        st.success(
            f"✅ **Goal Confirmed: {diagnostic_goal}**\n\n"
            f"{backward_result['message']}"
        )

    else:

        st.info(
            f"❌ **Goal Not Confirmed: {diagnostic_goal}**\n\n"
            f"{backward_result['message']}"
        )

# ==========================================
# SELECT LIVE DATA RECORD
# ==========================================

st.subheader("📡 Live Vehicle Monitoring Simulation")

record_number = st.slider(
    "Select a vehicle data record",
    min_value=0,
    max_value=len(df) - 1,
    value=0
)

vehicle = df.iloc[record_number]


# ==========================================
# SENSOR STATUS HELPERS
# ==========================================

def get_temp_status(value):
    if value > 110:
        return "🔴 High"
    elif value > 100:
        return "🟡 Warning"
    return "🟢 Normal"


def get_battery_status(value):
    if value < 11.7:
        return "🔴 Low"
    elif value < 12.0:
        return "🟡 Warning"
    return "🟢 Normal"


def get_oil_status(value):
    if value < 25:
        return "🔴 Low"
    elif value < 30:
        return "🟡 Warning"
    return "🟢 Normal"


def get_vibration_status(value):
    if value > 5:
        return "🔴 High"
    elif value > 4:
        return "🟡 Warning"
    return "🟢 Normal"


# ==========================================
# LIVE SENSOR CARDS
# ==========================================

st.subheader("🔧 Current Vehicle Sensor Readings")

c1, c2, c3, c4 = st.columns(4)

with c1:
    st.metric(
        "🌡️ Engine Temperature",
        f"{vehicle['engine_temperature_c']:.1f} °C",
        get_temp_status(vehicle["engine_temperature_c"])
    )

with c2:
    st.metric(
        "🔋 Battery Voltage",
        f"{vehicle['battery_voltage_v']:.2f} V",
        get_battery_status(vehicle["battery_voltage_v"])
    )

with c3:
    st.metric(
        "⚙️ Engine RPM",
        f"{vehicle['engine_rpm']:.0f} RPM"
    )

with c4:
    st.metric(
        "🛢️ Oil Pressure",
        f"{vehicle['oil_pressure']:.1f}",
        get_oil_status(vehicle["oil_pressure"])
    )

c5, c6, c7, c8 = st.columns(4)

with c5:
    st.metric(
        "📳 Vibration",
        f"{vehicle['vibration_level']:.2f}",
        get_vibration_status(vehicle["vibration_level"])
    )

with c6:
    st.metric(
        "🚘 Vehicle Age",
        f"{vehicle['vehicle_age_years']} Years"
    )

with c7:
    st.metric(
        "🛣️ Mileage",
        f"{vehicle['mileage_km']:,} KM"
    )

with c8:
    st.metric(
        "🌤️ Ambient Temperature",
        f"{vehicle['ambient_temperature_c']:.1f} °C"
    )

# ==========================================
# LIVE SYSTEM STATUS
# ==========================================

critical_count = 0
warning_count = 0

if vehicle["engine_temperature_c"] > 110:
    critical_count += 1
elif vehicle["engine_temperature_c"] > 100:
    warning_count += 1

if vehicle["battery_voltage_v"] < 11.7:
    critical_count += 1
elif vehicle["battery_voltage_v"] < 12.0:
    warning_count += 1

if vehicle["oil_pressure"] < 25:
    critical_count += 1
elif vehicle["oil_pressure"] < 30:
    warning_count += 1

if vehicle["vibration_level"] > 5:
    critical_count += 1
elif vehicle["vibration_level"] > 4:
    warning_count += 1

if critical_count > 0:
    st.error(
        f"🚨 LIVE STATUS: {critical_count} critical sensor alert(s) detected."
    )
elif warning_count > 0:
    st.warning(
        f"⚠️ LIVE STATUS: {warning_count} sensor warning(s) detected."
    )
else:
    st.success(
        "🟢 LIVE STATUS: All major sensors are operating normally."
    )


st.divider()


# ==========================================
# DYNAMIC GRAPHS
# ==========================================

st.subheader("📊 Live Data Analysis")

graph1, graph2, graph3 = st.columns([1.4, 1, 1])


# ------------------------------------------
# GRAPH 1: SENSOR READINGS OVER TIME
# ------------------------------------------

with graph1:

    st.write("### 📈 Sensor Readings Over Time")

    # Take 20 records around selected vehicle
    start = max(0, record_number - 10)
    end = min(len(df), record_number + 11)

    history = df.iloc[start:end].copy()

    # Use record number as simulated time
    history["time"] = range(start, end)

    fig, ax = plt.subplots(figsize=(7, 4))

    ax.plot(
        history["time"],
        history["engine_temperature_c"],
        marker="o",
        label="Engine Temperature"
    )

    ax.plot(
        history["time"],
        history["engine_rpm"] / 30,
        marker="o",
        label="RPM (scaled)"
    )

    ax.plot(
        history["time"],
        history["battery_voltage_v"] * 8,
        marker="o",
        label="Battery Voltage (scaled)"
    )

    ax.plot(
        history["time"],
        history["vibration_level"] * 10,
        marker="o",
        label="Vibration (scaled)"
    )

    # Highlight current selected record
    ax.axvline(
        record_number,
        linestyle="--",
        label="Current Vehicle"
    )

    ax.set_xlabel("Simulated Time / Record Sequence")
    ax.set_ylabel("Sensor Reading (visual scale)")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)

    st.pyplot(fig)


# ------------------------------------------
# GRAPH 2: BREAKDOWN ANALYSIS
# ------------------------------------------

with graph2:

    st.write("### 📊 Breakdown Count by Temperature")

    # Use nearby records so graph changes
    temp_data = history.copy()

    bins = [0, 80, 90, 100, 110, 200]
    labels = ["<80°C", "80-90°C", "90-100°C", "100-110°C", ">110°C"]

    temp_data["temp_range"] = pd.cut(
        temp_data["engine_temperature_c"],
        bins=bins,
        labels=labels
    )

    # Count failures in each temperature range
    if "breakdown_occurred" in temp_data.columns:

        breakdown_yes = temp_data[
            temp_data["breakdown_occurred"].astype(str).str.lower().isin(
                ["yes", "1", "true"]
            )
        ]

        breakdown_counts = (
            breakdown_yes["temp_range"]
            .value_counts()
            .reindex(labels, fill_value=0)
        )

    else:
        breakdown_counts = (
            temp_data["temp_range"]
            .value_counts()
            .reindex(labels, fill_value=0)
        )

    fig, ax = plt.subplots(figsize=(5, 4))

    ax.bar(
        breakdown_counts.index.astype(str),
        breakdown_counts.values
    )

    ax.set_xlabel("Temperature Range")
    ax.set_ylabel("Breakdown Count")

    plt.xticks(rotation=30)

    st.pyplot(fig)


# ------------------------------------------
# GRAPH 3: FAILURE VS NON-FAILURE
# ------------------------------------------

with graph3:

    st.write("### 🔴 Failure vs Non-Failure")

    # Use nearby records for dynamic chart
    if "breakdown_occurred" in history.columns:

        status_counts = (
            history["breakdown_occurred"]
            .astype(str)
            .value_counts()
        )

        failure_count = 0
        non_failure_count = 0

        for status, count in status_counts.items():

            status_lower = str(status).lower()

            if status_lower in ["yes", "1", "true", "failure"]:
                failure_count += count
            else:
                non_failure_count += count

    else:
        failure_count = 0
        non_failure_count = len(history)

    fig, ax = plt.subplots(figsize=(4, 4))

    values = [failure_count, non_failure_count]
    labels_pie = ["Failure", "No Failure"]

    if sum(values) == 0:
        values = [1, 1]

    ax.pie(
        values,
        labels=labels_pie,
        autopct="%1.1f%%",
        startangle=90
    )

    ax.set_title(
        f"Nearby Records: {len(history)}"
    )

    st.pyplot(fig)


st.divider()


# ==========================================
# AI PREDICTION
# ==========================================

st.subheader("Random Forest-Risk level Prediction")
st.caption(
    "Algorithm Used: Random Forest Classifier | "
    "Input: Vehicle Sensor Data | Output: Breakdown Risk & Probability"
)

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

vehicle_input = pd.DataFrame([{
    feature: vehicle[feature]
    for feature in features
}])

prediction = model.predict(vehicle_input)[0]
probability = model.predict_proba(vehicle_input)[0][1] * 100

p1, p2 = st.columns(2)

with p1:

    if prediction == 1:
        st.error("🚨 HIGH BREAKDOWN RISK")
    else:
        st.success("🟢 LOW BREAKDOWN RISK")

with p2:

    st.metric(
        "Breakdown Probability",
        f"{probability:.2f}%"
    )


# ==========================================
# INTELLIGENT ALERTS
# ==========================================

st.subheader("🚨 Intelligent Alerts")

alerts = []

if vehicle["engine_temperature_c"] > 110:
    alerts.append(
        "🔴 Critical: Engine temperature is above the safe range."
    )

if vehicle["battery_voltage_v"] < 11.7:
    alerts.append(
        "🟡 Warning: Battery voltage is low."
    )

if vehicle["oil_pressure"] < 25:
    alerts.append(
        "🔴 Critical: Oil pressure is low."
    )

if vehicle["vibration_level"] > 5:
    alerts.append(
        "🟡 Warning: Abnormal vibration detected."
    )

if alerts:
    for alert in alerts:
        st.warning(alert)
else:
    st.success(
        "🟢 No critical sensor alerts detected."
    )


st.divider()


# ==========================================
# EXPLAINABLE AI
# ==========================================

st.subheader("🧠Knowledge based - AI Reasoning !")
st.caption(
    "Rule-Based Reasoning | Analyzes sensor conditions to identify "
    "possible problems, reasons, and recommendations"
)

diagnoses = diagnose_vehicle(
    engine_temperature=vehicle["engine_temperature_c"],
    battery_voltage=vehicle["battery_voltage_v"],
    oil_pressure=vehicle["oil_pressure"],
    vibration_level=vehicle["vibration_level"],
    vehicle_age=vehicle["vehicle_age_years"],
    mileage=vehicle["mileage_km"]
)

if diagnoses:

    for item in diagnoses:

        with st.expander(
            f"🔧 {item['problem']}",
            expanded=True
        ):

            st.write(
                "**Symptoms:**",
                item["symptoms"]
            )

            st.write(
                "**Reason:**",
                item["reason"]
            )

            st.write(
                "**Recommendation:**",
                item["recommendation"]
            )

else:

    st.success(
        "🟢 No major problems identified by the knowledge base."
    )


# ==========================================
# IMPORTANT DATA INSIGHTS
# ==========================================

st.divider()

st.subheader("💡 Important Data Insights")

i1, i2, i3 = st.columns(3)

with i1:
    avg_temp_failure = df[
        df["breakdown_occurred"] == 1
    ]["engine_temperature_c"].mean()

    st.info(
        f"🌡️ Failure cases have an average engine "
        f"temperature of {avg_temp_failure:.1f} °C."
    )

with i2:
    avg_battery_failure = df[
        df["breakdown_occurred"] == 1
    ]["battery_voltage_v"].mean()

    st.info(
        f"🔋 Failure cases have an average battery "
        f"voltage of {avg_battery_failure:.2f} V."
    )

with i3:
   
    failure_values = (
    df["breakdown_occurred"]
    .astype(str)
    .str.strip()
    .str.lower()
    .isin(["yes", "1", "true", "failure"])
)

    failure_rate = failure_values.mean() * 100

    st.info(
        f"🚗 Overall breakdown rate in the dataset: "
        f"{failure_rate:.1f}%."
    )


# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(
    "Academic Prototype | Intelligent Data Analysis + "
    "Random Forest + Knowledge-Based Explainable Reasoning"
)