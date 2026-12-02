# Pandas basics I use as a data engineer, shown on the Cat fleet data.
# Run:  python src/pandas_demo.py

from pathlib import Path

import pandas as pd

pd.set_option("display.width", 120)
data_dir = Path(__file__).resolve().parent.parent / "data"


def title(text):
    print(f"\n--- {text} ---")


# 1. Create a DataFrame from a list of records (like rows coming from an API or a stream)
title("1. Create a DataFrame")
records = [
    {"serial": "EXC-320-001", "model": "320 Excavator", "dealer_id": 1, "engine_hours": 1240, "fuel_gal": 38.0},
    {"serial": "DOZ-D6-101", "model": "D6 Dozer", "dealer_id": 2, "engine_hours": 880, "fuel_gal": None},
    {"serial": "TRK-797-301", "model": "797F Haul Truck", "dealer_id": 4, "engine_hours": 2150, "fuel_gal": 690.0},
    {"serial": "EXC-336-401", "model": "336 Excavator", "dealer_id": 3, "engine_hours": 300, "fuel_gal": 25.0},
]
df = pd.DataFrame(records)
print(df)

# same thing from a file
dealers = pd.read_csv(data_dir / "dealers.csv")
print("\ndealers.csv:")
print(dealers)


# 2. One column -> Series
title('2. Select one column: df["serial"]')
print(df["serial"])


# 3. Several columns -> DataFrame (note the double brackets)
title('3. Select several columns: df[["serial", "engine_hours"]]')
print(df[["serial", "engine_hours"]])


# 4. Filter rows
title("4. Filter rows: engine_hours > 1000")
print(df[df["engine_hours"] > 1000])

# two conditions: use & and wrap each one in brackets
print("\nmore than 500 hours AND dealer 1:")
print(df[(df["engine_hours"] > 500) & (df["dealer_id"] == 1)])


# 5. Missing values
title("5. Missing values: fillna")
print("missing per column:")
print(df.isna().sum())

df["fuel_gal"] = df["fuel_gal"].fillna(df["fuel_gal"].median())
print("\nafter filling fuel with the median:")
print(df)


# 6. Apply a function to a column
title("6. Apply a function")


def service_flag(hours):
    if hours > 1000:
        return "SERVICE_DUE"
    return "OK"


df["status"] = df["engine_hours"].apply(service_flag)
print(df[["serial", "engine_hours", "status"]])

# simple math doesn't need apply - pandas does the whole column at once (faster)
df["engine_days"] = (df["engine_hours"] / 24).round(1)
print(df[["serial", "engine_days"]])


# 7. Merge (SQL join)
title("7. Merge with the dealer list")
inner = pd.merge(df, dealers, on="dealer_id")             # default is inner
left = pd.merge(df, dealers, on="dealer_id", how="left")  # keeps every machine
print(f"inner join: {len(inner)} rows  <- EXC-336-401 is gone (dealer 3 isn't in the list)")
print(f"left join:  {len(left)} rows")
print(left[["serial", "dealer_id", "dealer_name", "region"]])

print("\nmachines with no dealer:")
print(left[left["dealer_name"].isna()][["serial", "dealer_id"]])


# 8. Group by
title("8. Group by region")
print(left.groupby("region")[["engine_hours", "fuel_gal"]].sum())

print("\nwith named results:")
print(left.groupby("region").agg(
    machines=("serial", "count"),
    total_hours=("engine_hours", "sum"),
    avg_fuel=("fuel_gal", "mean"),
))

# careful: rows with no region are dropped unless dropna=False
print("\nincluding the machine with no region:")
print(left.groupby("region", dropna=False)["serial"].count())


# 9. To a list of dicts (for DynamoDB, JSON, an API response)
title('9. to_dict("records")')
print(df[["serial", "status"]].to_dict("records"))


# 10. Build a Series from a plain Python list
title("10. pd.Series from a list")
results = []
for hours in df["engine_hours"]:
    results.append("yes" if hours > 500 else "no")

df["heavy_use"] = pd.Series(results, index=df.index)
print(df[["serial", "engine_hours", "heavy_use"]])


# 11. Loop over rows
title("11. Loop over rows")
for i, row in df.iterrows():
    print(i, row["serial"], row["status"])

print("\nitertuples is faster:")
for row in df.itertuples(index=False):
    print(row.serial, row.status)

print("\nfastest to slowest: whole-column math > apply > itertuples > iterrows")