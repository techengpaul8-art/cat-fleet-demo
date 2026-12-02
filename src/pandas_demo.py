"""
Pandas essentials for a Data Engineer - walkthrough on Cat fleet data
Run:  python src/pandas_demo.py
Each section = one Pandas command from the job prep list.
"""

# 1. Import Pandas
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"

pd.set_option("display.width", 120)


def section(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


# 2. Create a DataFrame
section("2. Create DataFrame  ->  pd.DataFrame(data)")
data = [
    {"serial": "EXC-320-001", "model": "320 Excavator", "dealer_id": 1, "engine_hours": 1240, "fuel_gal": 38.0},
    {"serial": "DOZ-D6-101",  "model": "D6 Dozer",      "dealer_id": 2, "engine_hours": 880,  "fuel_gal": None},
    {"serial": "TRK-797-301", "model": "797F Haul Truck", "dealer_id": 4, "engine_hours": 2150, "fuel_gal": 690.0},
    {"serial": "EXC-336-401", "model": "336 Excavator", "dealer_id": 3, "engine_hours": 300,  "fuel_gal": 25.0},
]
df = pd.DataFrame(data)   # list of dicts -> table (like records arriving from Kinesis / an API)
print(df)

# Same thing from a file (how it works in the pipeline)
machines = pd.read_csv(DATA / "machines.csv")
dealers = pd.read_csv(DATA / "dealers.csv")
print(f"\nmachines.csv loaded: {machines.shape[0]} rows, {machines.shape[1]} columns")


# 3. Select a column  -> returns a Series
section('3. Select a column  ->  df["serial"]')
print(df["serial"])
print("type:", type(df["serial"]).__name__)


# 4. Filter rows
section('4. Filter rows  ->  df[df["engine_hours"] > 1000]')
print(df[df["engine_hours"] > 1000])

print("\nMultiple conditions use & | with parentheses:")
print(df[(df["engine_hours"] > 500) & (df["dealer_id"] == 1)])


# 5. Select multiple columns  -> double brackets, returns a DataFrame
section('5. Select multiple columns  ->  df[["serial", "engine_hours"]]')
print(df[["serial", "engine_hours"]])
print("type:", type(df[["serial", "engine_hours"]]).__name__)


# 6. Handle missing values
section("6. Handle missing values  ->  df.fillna(...)")
print("Missing per column:\n", df.isna().sum(), sep="")
df_filled = df.fillna({"fuel_gal": 0})          # simple: fill with 0
print("\nfillna with 0:\n", df_filled, sep="")

# Better for sensor data: median, so one bad reading doesn't skew it
df["fuel_gal"] = df["fuel_gal"].fillna(df["fuel_gal"].median())
print("\nfillna with median:\n", df, sep="")


# 7. Apply a function
section('7. Apply a function  ->  df["engine_hours"].apply(func)')

def service_flag(hours):
    return "SERVICE_DUE" if hours > 1000 else "OK"

df["status"] = df["engine_hours"].apply(service_flag)
print(df[["serial", "engine_hours", "status"]])

print("\nVectorized is faster when possible (no Python loop):")
df["hours_per_100"] = df["engine_hours"] / 100
print(df[["serial", "hours_per_100"]])


# 8. Merge DataFrames  (SQL JOIN)
section('8. Merge DataFrames  ->  pd.merge(df1, df2, on="dealer_id")')
inner = pd.merge(df, dealers, on="dealer_id")              # default = INNER
left = pd.merge(df, dealers, on="dealer_id", how="left")   # keep all machines
print(f"INNER join rows: {len(inner)}   (EXC-336-401 silently dropped - dealer 3 not in master)")
print(f"LEFT  join rows: {len(left)}")
print(left[["serial", "dealer_id", "dealer_name", "region"]])
print("\nOrphans (no matching dealer):")
print(left[left["dealer_name"].isna()][["serial", "dealer_id"]])


# 9. Group data
section('9. Group data  ->  df.groupby("region").sum()')
print(left.groupby("region")[["engine_hours", "fuel_gal"]].sum())   # pick numeric cols first

print("\nNamed aggregations (more control):")
print(left.groupby("region").agg(machines=("serial", "count"),
                                 total_hours=("engine_hours", "sum"),
                                 avg_fuel=("fuel_gal", "mean")))
print("\nNote: groupby drops NaN keys by default -> the orphan machine is missing above.")
print(left.groupby("region", dropna=False)["serial"].count())


# 10. Convert to dictionaries
section('10. Convert to dictionaries  ->  df.to_dict("records")')
records = df[["serial", "status"]].to_dict("records")
print(records)
print("\nUse: write to DynamoDB with batch_writer, or return JSON from a Lambda / API.")


# 11. Return a Series
section("11. Return a Series  ->  pd.Series(results)")
results = []
for hours in df["engine_hours"]:
    results.append(round(hours / 24, 1))       # e.g. results from a loop or an API call
days_running = pd.Series(results, index=df.index, name="days_running")
print(days_running)
df["days_running"] = days_running             # attach back as a column
print(df[["serial", "engine_hours", "days_running"]])


# 12. Iterate through rows
section("12. Iterate through rows  ->  df.iterrows()")
for idx, row in df.iterrows():
    print(idx, row["serial"], row["status"])

print("\nitertuples() is faster and keeps types:")
for row in df.itertuples(index=False):
    print(row.serial, row.status)

print("\nRule of thumb: vectorized  >  apply  >  itertuples  >  iterrows")
