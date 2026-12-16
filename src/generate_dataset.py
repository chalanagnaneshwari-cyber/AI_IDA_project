import pandas as pd
import numpy as np
import random
from datetime import datetime, timedelta

# For reproducible results
np.random.seed(42)
random.seed(42)

NUM_RECORDS = 5000

# Indian vehicle information
brands = ["Maruti Suzuki", "Hyundai", "Tata", "Mahindra", "Honda", "Toyota"]
vehicle_types = ["Hatchback", "Sedan", "SUV"]

cities = [
    "Bengaluru", "Mumbai", "Delhi",
    "Chennai", "Hyderabad", "Pune",
    "Kolkata", "Mysuru"
]

traffic_conditions = ["Low", "Medium", "Heavy"]
road_conditions = ["Good", "Average", "Poor"]

records = []

for i in range(1, NUM_RECORDS + 1):

    # Basic vehicle information
    vehicle_id = f"IND_CAR_{i:04d}"
    brand = random.choice(brands)
    vehicle_type = random.choice(vehicle_types)

    vehicle_age = random.randint(1, 15)
    mileage = random.randint(5000, 200000)
    city = random.choice(cities)

    # Indian environmental conditions
    ambient_temp = round(random.uniform(20, 45), 1)
    traffic = random.choice(traffic_conditions)
    road = random.choice(road_conditions)

    # Sensor values
    engine_temp = round(
        ambient_temp + random.uniform(45, 75)
        + (5 if traffic == "Heavy" else 0),
        1
    )

    battery_voltage = round(random.uniform(11.0, 14.2), 2)
    rpm = random.randint(700, 4500)
    oil_pressure = round(random.uniform(18, 65), 1)
    coolant_level = random.choice(["Normal", "Normal", "Normal", "Low"])
    vibration = round(
        random.uniform(0.5, 5.0)
        + (2 if road == "Poor" else 0),
        2
    )

    # -----------------------------
    # Breakdown logic
    # -----------------------------

    breakdown_type = "No Breakdown"
    risk_score = 0

    # Engine overheating conditions
    if engine_temp > 110 and coolant_level == "Low":
        risk_score += 45
        breakdown_type = "Engine Overheating"

    # Battery failure conditions
    if battery_voltage < 11.7:
        risk_score += 35
        if breakdown_type == "No Breakdown":
            breakdown_type = "Battery Failure"

    # Oil pressure problem
    if oil_pressure < 25:
        risk_score += 30
        if breakdown_type == "No Breakdown":
            breakdown_type = "Low Oil Pressure"

    # High vibration
    if vibration > 5:
        risk_score += 25
        if breakdown_type == "No Breakdown":
            breakdown_type = "Engine Vibration Issue"

    # Vehicle age and mileage increase risk
    if vehicle_age > 10:
        risk_score += 10

    if mileage > 150000:
        risk_score += 10

    # Add a little natural variation
    risk_score += random.randint(0, 15)
    risk_score = min(risk_score, 100)

    # Risk category
    if risk_score >= 60:
        breakdown_risk = "High"
        breakdown_occurred = "Yes"
    elif risk_score >= 30:
        breakdown_risk = "Medium"
        breakdown_occurred = random.choice(["Yes", "No"])
    else:
        breakdown_risk = "Low"
        breakdown_occurred = "No"

    # Create timestamp
    start_date = datetime(2025, 1, 1)
    timestamp = start_date + timedelta(
        days=random.randint(0, 600),
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59)
    )

    records.append([
        vehicle_id, brand, vehicle_type, vehicle_age,
        mileage, city, ambient_temp, traffic, road,
        engine_temp, battery_voltage, rpm, oil_pressure,
        coolant_level, vibration, breakdown_risk,
        breakdown_occurred, breakdown_type, timestamp
    ])


# Create DataFrame
columns = [
    "vehicle_id",
    "vehicle_brand",
    "vehicle_type",
    "vehicle_age_years",
    "mileage_km",
    "city",
    "ambient_temperature_c",
    "traffic_condition",
    "road_condition",
    "engine_temperature_c",
    "battery_voltage_v",
    "engine_rpm",
    "oil_pressure",
    "coolant_level",
    "vibration_level",
    "breakdown_risk",
    "breakdown_occurred",
    "breakdown_type",
    "timestamp"
]

df = pd.DataFrame(records, columns=columns)

# Save dataset
output_path = "data/explainable_car_breakdown_dataset.csv"
df.to_csv(output_path, index=False)

print("Dataset generated successfully!")
print(f"Total records: {len(df)}")
print(f"Dataset saved to: {output_path}")

print("\nFirst 5 records:")
print(df.head())

print("\nBreakdown distribution:")
print(df["breakdown_type"].value_counts())