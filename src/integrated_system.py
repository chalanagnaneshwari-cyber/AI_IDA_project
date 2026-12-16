import os
import sys
import joblib
import pandas as pd

# Add the src folder so we can import the knowledge base
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from knowledge_base import diagnose_vehicle


# ==========================================
# FIND PROJECT PATH
# ==========================================

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

model_path = os.path.join(
    BASE_DIR,
    "app",
    "car_breakdown_model.pkl"
)

# Load trained AI model
model = joblib.load(model_path)

print("AI model loaded successfully!")


# ==========================================
# SAMPLE VEHICLE SENSOR INPUT
# ==========================================

vehicle_data = {
    "vehicle_age_years": 12,
    "mileage_km": 170000,
    "ambient_temperature_c": 38,
    "engine_temperature_c": 115,
    "battery_voltage_v": 11.5,
    "engine_rpm": 3200,
    "oil_pressure": 22,
    "vibration_level": 6.2
}


# ==========================================
# AI PREDICTION
# ==========================================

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

prediction = model.predict(input_df)[0]
probability = model.predict_proba(input_df)[0][1] * 100


# ==========================================
# DISPLAY AI RESULT
# ==========================================

print("\n" + "=" * 55)
print("EXPLAINABLE CAR BREAKDOWN SYSTEM")
print("=" * 55)

if prediction == 1:
    print("\n🚨 AI PREDICTION: BREAKDOWN RISK DETECTED")
else:
    print("\n🟢 AI PREDICTION: NO IMMEDIATE BREAKDOWN RISK")

print(f"Breakdown Probability: {probability:.2f}%")


# ==========================================
# KNOWLEDGE-BASED REASONING
# ==========================================

diagnoses = diagnose_vehicle(
    engine_temperature=vehicle_data["engine_temperature_c"],
    battery_voltage=vehicle_data["battery_voltage_v"],
    oil_pressure=vehicle_data["oil_pressure"],
    vibration_level=vehicle_data["vibration_level"],
    vehicle_age=vehicle_data["vehicle_age_years"],
    mileage=vehicle_data["mileage_km"]
)


# ==========================================
# EXPLAINABLE OUTPUT
# ==========================================

print("\n" + "=" * 55)
print("EXPLAINABLE DIAGNOSIS")
print("=" * 55)

for item in diagnoses:
    print("\n🔧 Possible Problem:", item["problem"])
    print("📌 Symptoms:", item["symptoms"])
    print("💡 Reason:", item["reason"])
    print("✅ Recommendation:", item["recommendation"])