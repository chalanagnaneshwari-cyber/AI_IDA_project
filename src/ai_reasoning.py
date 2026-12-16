# ==========================================
# EXPLAINABLE CAR AI REASONING ENGINE
# Knowledge Representation
# Forward Chaining
# Backward Chaining
# ==========================================


# ------------------------------------------
# FORWARD CHAINING
# ------------------------------------------
# Starts with sensor facts and finds problems.

def forward_chaining(sensor_data):

    conclusions = []

    temperature = sensor_data["engine_temperature_c"]
    battery = sensor_data["battery_voltage_v"]
    oil = sensor_data["oil_pressure"]
    vibration = sensor_data["vibration_level"]

    # Knowledge Base Rules

    if temperature > 110:
        conclusions.append({
            "problem": "Engine Overheating",
            "evidence": f"Engine temperature is {temperature:.1f} °C",
            "reason": "The temperature is above the safe operating range.",
            "recommendation": "Stop the vehicle safely and inspect the cooling system."
        })

    if battery < 11.7:
        conclusions.append({
            "problem": "Low Battery",
            "evidence": f"Battery voltage is {battery:.2f} V",
            "reason": "The battery voltage is below the normal range.",
            "recommendation": "Check the battery and charging system."
        })

    if oil < 25:
        conclusions.append({
            "problem": "Low Oil Pressure",
            "evidence": f"Oil pressure is {oil:.1f}",
            "reason": "Low oil pressure may reduce engine lubrication.",
            "recommendation": "Check engine oil level and lubrication system."
        })

    if vibration > 5:
        conclusions.append({
            "problem": "Abnormal Vibration",
            "evidence": f"Vibration level is {vibration:.2f}",
            "reason": "The vibration level is above the normal threshold.",
            "recommendation": "Inspect the engine and mechanical components."
        })

    # If no rules match
    if not conclusions:
        conclusions.append({
            "problem": "No Major Fault Detected",
            "evidence": "Current sensor readings are within normal limits.",
            "reason": "No fault rule was triggered.",
            "recommendation": "Continue regular vehicle monitoring."
        })

    return conclusions


# ------------------------------------------
# BACKWARD CHAINING
# ------------------------------------------
# Starts with a suspected problem (goal)
# and checks sensor evidence to confirm it.

def backward_chaining(sensor_data, goal):

    temperature = sensor_data["engine_temperature_c"]
    battery = sensor_data["battery_voltage_v"]
    oil = sensor_data["oil_pressure"]
    vibration = sensor_data["vibration_level"]

    goals = {

        "Engine Overheating": {
            "condition": temperature > 110,
            "evidence": f"Engine temperature = {temperature:.1f} °C. Required: > 110 °C."
        },

        "Low Battery": {
            "condition": battery < 11.7,
            "evidence": f"Battery voltage = {battery:.2f} V. Required: < 11.7 V."
        },

        "Low Oil Pressure": {
            "condition": oil < 25,
            "evidence": f"Oil pressure = {oil:.1f}. Required: < 25."
        },

        "Abnormal Vibration": {
            "condition": vibration > 5,
            "evidence": f"Vibration level = {vibration:.2f}. Required: > 5."
        }
    }

    if goal not in goals:
        return {
            "confirmed": False,
            "message": "Unknown diagnostic goal."
        }

    result = goals[goal]

    return {
        "confirmed": result["condition"],
        "message": result["evidence"]
    }