import pandas as pd
import os

# ==========================================
# PATH SETUP
# ==========================================

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

raw_path = os.path.join(
    BASE_DIR,
    "data",
    "explainable_car_breakdown_raw_uncleaned.csv"
)

cleaned_path = os.path.join(
    BASE_DIR,
    "data",
    "explainable_car_breakdown_dataset.csv"
)


# ==========================================
# STEP 1: LOAD RAW DATA
# ==========================================

print("\n" + "=" * 55)
print("🚗 CAR BREAKDOWN DATA CLEANING PROCESS")
print("=" * 55)

df = pd.read_csv(raw_path)

print("\n📂 STEP 1: RAW DATA LOADED")
print(f"Total rows: {df.shape[0]}")
print(f"Total columns: {df.shape[1]}")


# ==========================================
# STEP 2: CHECK MISSING VALUES
# ==========================================

print("\n🔍 STEP 2: CHECKING MISSING VALUES")

missing_before = df.isnull().sum()
print(missing_before[missing_before > 0])

print(f"\nTotal missing values: {df.isnull().sum().sum()}")


# ==========================================
# STEP 3: HANDLE MISSING VALUES
# ==========================================

print("\n🧹 STEP 3: HANDLING MISSING VALUES")

numeric_columns = df.select_dtypes(include="number").columns

for column in numeric_columns:
    if df[column].isnull().sum() > 0:
        median_value = df[column].median()
        df[column] = df[column].fillna(median_value)

print("✅ Missing numeric values replaced using median.")

print(f"Missing values after cleaning: {df.isnull().sum().sum()}")


# ==========================================
# STEP 4: REMOVE DUPLICATES
# ==========================================

print("\n🔁 STEP 4: CHECKING DUPLICATE RECORDS")

duplicates_before = df.duplicated().sum()

print(f"Duplicate rows found: {duplicates_before}")

df = df.drop_duplicates()

print(f"Rows after removing duplicates: {df.shape[0]}")


# ==========================================
# STEP 5: STANDARDIZE TEXT DATA
# ==========================================

print("\n🔤 STEP 5: STANDARDIZING INCONSISTENT TEXT")

text_columns = df.select_dtypes(include="object").columns

for column in text_columns:
    df[column] = (
        df[column]
        .astype(str)
        .str.strip()
        .str.lower()
    )

print("✅ Extra spaces removed.")
print("✅ Text values converted to lowercase.")

print("\nBreakdown status values after standardization:")
print(df["breakdown_occurred"].value_counts())


# ==========================================
# STEP 6: HANDLE INVALID SENSOR VALUES
# ==========================================

print("\n⚠️ STEP 6: CHECKING INVALID SENSOR VALUES")

# Battery voltage cannot be zero or negative
invalid_battery = (df["battery_voltage_v"] <= 0).sum()

# Engine temperature outside a reasonable range
invalid_temperature = (
    (df["engine_temperature_c"] < 0) |
    (df["engine_temperature_c"] > 200)
).sum()

# Oil pressure cannot be zero or negative
invalid_oil = (df["oil_pressure"] <= 0).sum()

print(f"Invalid battery values: {invalid_battery}")
print(f"Invalid engine temperature values: {invalid_temperature}")
print(f"Invalid oil pressure values: {invalid_oil}")


# Replace invalid values with median

if invalid_battery > 0:
    median_battery = df.loc[
        df["battery_voltage_v"] > 0,
        "battery_voltage_v"
    ].median()

    df.loc[
        df["battery_voltage_v"] <= 0,
        "battery_voltage_v"
    ] = median_battery


if invalid_temperature > 0:
    valid_temp = df.loc[
        (df["engine_temperature_c"] >= 0) &
        (df["engine_temperature_c"] <= 200),
        "engine_temperature_c"
    ].median()

    df.loc[
        (df["engine_temperature_c"] < 0) |
        (df["engine_temperature_c"] > 200),
        "engine_temperature_c"
    ] = valid_temp


if invalid_oil > 0:
    median_oil = df.loc[
        df["oil_pressure"] > 0,
        "oil_pressure"
    ].median()

    df.loc[
        df["oil_pressure"] <= 0,
        "oil_pressure"
    ] = median_oil

print("✅ Invalid sensor values corrected using median values.")


# ==========================================
# STEP 7: FINAL VALIDATION
# ==========================================

print("\n📊 STEP 7: FINAL DATA VALIDATION")

print(f"Final rows: {df.shape[0]}")
print(f"Final columns: {df.shape[1]}")
print(f"Missing values remaining: {df.isnull().sum().sum()}")
print(f"Duplicate rows remaining: {df.duplicated().sum()}")


# ==========================================
# STEP 8: SAVE CLEANED DATA
# ==========================================

df.to_csv(cleaned_path, index=False)

print("\n" + "=" * 55)
print("✅ DATA CLEANING COMPLETED SUCCESSFULLY!")
print(f"💾 Cleaned dataset saved as:")
print(cleaned_path)
print("=" * 55)