import pandas as pd

# Load the dataset
df = pd.read_csv("data/explainable_car_breakdown_dataset.csv")

print("=" * 50)
print("EXPLAINABLE CAR BREAKDOWN DATA ANALYSIS")
print("=" * 50)

# 1. Dataset shape
print("\n1. DATASET SHAPE")
print("Rows:", df.shape[0])
print("Columns:", df.shape[1])

# 2. First 5 records
print("\n2. FIRST 5 RECORDS")
print(df.head())

# 3. Column names
print("\n3. COLUMN NAMES")
print(df.columns.tolist())

# 4. Data information
print("\n4. DATA TYPES AND MISSING VALUES")
print(df.info())

# 5. Missing values
print("\n5. MISSING VALUES")
print(df.isnull().sum())

# 6. Duplicate records
print("\n6. DUPLICATE RECORDS")
print("Total duplicates:", df.duplicated().sum())

# 7. Statistical summary
print("\n7. STATISTICAL SUMMARY")
print(df.describe())

# 8. Breakdown distribution
print("\n8. BREAKDOWN DISTRIBUTION")
print(df["breakdown_type"].value_counts())

# 9. Breakdown risk distribution
print("\n9. BREAKDOWN RISK DISTRIBUTION")
print(df["breakdown_risk"].value_counts())