import random
from datetime import datetime


# ==========================================
# ONE CAR - LIVE SENSOR SIMULATION
# ==========================================

CAR_ID = "KA01-DEMO-2026"


def generate_sensor_reading():

    reading = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),

        "car_id": CAR_ID,

        "engine_temperature_c": round(
            random.uniform(75, 120), 1
        ),

        "battery_voltage_v": round(
            random.uniform(11.2, 13.0), 2
        ),

        "engine_rpm": random.randint(700, 4000),

        "oil_pressure": round(
            random.uniform(15, 60), 1
        ),

        "vibration_level": round(
            random.uniform(1, 7), 2
        )
    }

    return reading