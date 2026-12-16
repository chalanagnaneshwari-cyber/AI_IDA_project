import pandas as pd
import os
import joblib

from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix
)

# -----------------------------------
# 1. FIND PROJECT PATH AND LOAD DATA
# -----------------------------------

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

data_path = os.path.join(
    BASE_DIR,
    "data",
    "explainable_car_breakdown_dataset.csv"
)

df = pd.read_csv(data_path)

print("Dataset loaded successfully!")
print("Total records:", len(df))


# -----------------------------------
# 2. SELECT FEATURES AND TARGET
# -----------------------------------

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

X = df[features]

# Convert Yes/No into 1/0
y = df["breakdown_occurred"].map({
    "Yes": 1,
    "No": 0
})


# -----------------------------------
# 3. SPLIT TRAINING AND TEST DATA
# -----------------------------------

X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.2,
    random_state=42,
    stratify=y
)

print("\nTraining records:", len(X_train))
print("Testing records:", len(X_test))


# -----------------------------------
# 4. TRAIN RANDOM FOREST MODEL
# -----------------------------------

model = RandomForestClassifier(
    n_estimators=100,
    random_state=42
)

model.fit(X_train, y_train)

print("\nModel trained successfully!")


# -----------------------------------
# 5. MAKE PREDICTIONS
# -----------------------------------

y_pred = model.predict(X_test)

accuracy = accuracy_score(y_test, y_pred)

print("\nMODEL PERFORMANCE")
print("=" * 40)
print(f"Accuracy: {accuracy * 100:.2f}%")

print("\nClassification Report:")
print(classification_report(y_test, y_pred))

print("\nConfusion Matrix:")
print(confusion_matrix(y_test, y_pred))


# -----------------------------------
# 6. FEATURE IMPORTANCE
# -----------------------------------

importance_df = pd.DataFrame({
    "Feature": features,
    "Importance": model.feature_importances_
}).sort_values(by="Importance", ascending=False)

print("\nFEATURE IMPORTANCE")
print(importance_df)


# -----------------------------------
# 7. SAVE THE MODEL
# -----------------------------------

model_path = os.path.join(BASE_DIR, "app", "car_breakdown_model.pkl")

joblib.dump(model, model_path)

print("\nModel saved successfully!")
print("Location:", model_path)