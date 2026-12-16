import pandas as pd
import matplotlib.pyplot as plt

# Load dataset
df = pd.read_csv("data/explainable_car_breakdown_dataset.csv")

# Create images folder automatically
import os
os.makedirs("images", exist_ok=True)


# -----------------------------------
# GRAPH 1: Breakdown Type Distribution
# -----------------------------------
breakdown_counts = df["breakdown_type"].value_counts()

plt.figure(figsize=(10, 6))
breakdown_counts.plot(kind="bar")
plt.title("Breakdown Type Distribution")
plt.xlabel("Breakdown Type")
plt.ylabel("Number of Vehicles")
plt.xticks(rotation=30)
plt.tight_layout()
plt.savefig("images/breakdown_distribution.png")
plt.show()


# -----------------------------------
# GRAPH 2: Breakdown Risk Distribution
# -----------------------------------
risk_counts = df["breakdown_risk"].value_counts()

plt.figure(figsize=(7, 5))
risk_counts.plot(kind="bar")
plt.title("Breakdown Risk Distribution")
plt.xlabel("Risk Level")
plt.ylabel("Number of Vehicles")
plt.tight_layout()
plt.savefig("images/risk_distribution.png")
plt.show()


# -----------------------------------
# GRAPH 3: Engine Temperature vs Breakdown
# -----------------------------------
df.boxplot(
    column="engine_temperature_c",
    by="breakdown_occurred",
    figsize=(7, 5)
)

plt.title("Engine Temperature vs Breakdown")
plt.suptitle("")  # Removes automatic extra title
plt.xlabel("Breakdown Occurred")
plt.ylabel("Engine Temperature (°C)")
plt.tight_layout()
plt.savefig("images/temperature_vs_breakdown.png")
plt.show()


# -----------------------------------
# GRAPH 4: Correlation Heatmap
# -----------------------------------
numeric_columns = [
    "vehicle_age_years",
    "mileage_km",
    "ambient_temperature_c",
    "engine_temperature_c",
    "battery_voltage_v",
    "engine_rpm",
    "oil_pressure",
    "vibration_level"
]

correlation = df[numeric_columns].corr()

plt.figure(figsize=(10, 7))
plt.imshow(correlation, aspect="auto")
plt.colorbar()

plt.xticks(range(len(numeric_columns)), numeric_columns, rotation=45, ha="right")
plt.yticks(range(len(numeric_columns)), numeric_columns)

# Add correlation values inside the heatmap
for i in range(len(numeric_columns)):
    for j in range(len(numeric_columns)):
        plt.text(
            j, i,
            f"{correlation.iloc[i, j]:.2f}",
            ha="center",
            va="center",
            fontsize=8
        )

plt.title("Sensor and Vehicle Data Correlation")
plt.tight_layout()
plt.savefig("images/correlation_heatmap.png")
plt.show()

print("All graphs created successfully!")