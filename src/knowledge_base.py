# ==========================================
# EXPLAINABLE CAR BREAKDOWN KNOWLEDGE BASE
# ==========================================

def diagnose_vehicle(
    engine_temperature,
    battery_voltage,
    oil_pressure,
    vibration_level,
    vehicle_age,
    mileage
):
    """
    Knowledge-based reasoning using IF-THEN rules.
    Returns possible problems, symptoms, reasons
    and recommendations.
    """

    diagnoses = []

    # ----------------------------------
    # RULE 1: ENGINE OVERHEATING
    # ----------------------------------
    if engine_temperature > 110:
        diagnoses.append({
            "problem": "Engine Overheating",
            "symptoms": "High engine temperature",
            "reason": "Engine temperature is above the safe operating range.",
            "recommendation": (
                "Stop the vehicle safely, allow the engine to cool "
                "and inspect the cooling system."
            )
        })

    # ----------------------------------
    # RULE 2: BATTERY PROBLEM
    # ----------------------------------
    if battery_voltage < 11.7:
        diagnoses.append({
            "problem": "Battery Failure Risk",
            "symptoms": "Low battery voltage",
            "reason": "Battery voltage is below the normal operating range.",
            "recommendation": (
                "Check the battery and charging system."
            )
        })

    # ----------------------------------
    # RULE 3: LOW OIL PRESSURE
    # ----------------------------------
    if oil_pressure < 25:
        diagnoses.append({
            "problem": "Low Oil Pressure",
            "symptoms": "Low engine oil pressure",
            "reason": "Oil pressure is below the recommended range.",
            "recommendation": (
                "Check the engine oil level and lubrication system."
            )
        })

    # ----------------------------------
    # RULE 4: HIGH ENGINE VIBRATION
    # ----------------------------------
    if vibration_level > 5:
        diagnoses.append({
            "problem": "Engine Vibration Issue",
            "symptoms": "Abnormally high vibration",
            "reason": "Vibration level is above the normal range.",
            "recommendation": (
                "Inspect the engine and related mechanical components."
            )
        })

    # ----------------------------------
    # RULE 5: VEHICLE WEAR
    # ----------------------------------
    if vehicle_age > 10 and mileage > 150000:
        diagnoses.append({
            "problem": "High Vehicle Wear",
            "symptoms": "Old vehicle with high mileage",
            "reason": "Vehicle age and mileage indicate increased component wear.",
            "recommendation": (
                "Perform a complete preventive maintenance inspection."
            )
        })

    # ----------------------------------
    # FINAL RESULT
    # ----------------------------------
    if not diagnoses:
        diagnoses.append({
            "problem": "No Major Issue Detected",
            "symptoms": "All monitored values are within normal limits.",
            "reason": "No knowledge-base rule was triggered.",
            "recommendation": (
                "Continue regular vehicle maintenance."
            )
        })

    return diagnoses


# ==========================================
# TEST THE KNOWLEDGE BASE
# ==========================================

if __name__ == "__main__":

    print("=" * 55)
    print("EXPLAINABLE CAR BREAKDOWN KNOWLEDGE SYSTEM")
    print("=" * 55)

    # Test sensor values
    result = diagnose_vehicle(
        engine_temperature=115,
        battery_voltage=11.5,
        oil_pressure=22,
        vibration_level=6.2,
        vehicle_age=12,
        mileage=170000
    )

    print("\nDIAGNOSIS RESULTS:\n")

    for item in result:
        print("Problem:", item["problem"])
        print("Symptoms:", item["symptoms"])
        print("Reason:", item["reason"])
        print("Recommendation:", item["recommendation"])
        print("-" * 55)