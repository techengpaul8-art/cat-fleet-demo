# Cat fleet health pipeline
#
# Reads daily machine readings, cleans them, adds dealer and oil sample info,
# flags machines that need attention, and writes the results.
#
# Runs two ways:
#   - on AWS Lambda when a CSV lands in s3://<bucket>/raw/
#   - on my laptop:  python src/lambda_function.py
#
# Thresholds are demo values, not official Caterpillar limits.

import io
from pathlib import Path

import pandas as pd

CO2_PER_GALLON = 10.18  # kg of CO2 per gallon of diesel (EPA)


# ---------- 1. CLEAN ----------
def clean(machines):
    # same machine + same day sent twice -> keep one
    machines = machines.drop_duplicates(subset=["serial", "reading_ts"]).copy()

    # missing fuel -> use the median for that model
    # (a 797F haul truck burns far more than an excavator, so no overall average)
    model_median = machines.groupby("model")["fuel_gal"].transform("median")
    machines["fuel_gal"] = machines["fuel_gal"].fillna(model_median)
    machines["idle_hours"] = machines["idle_hours"].fillna(0)

    # rows that can't be true go to rejects instead of being deleted
    good = (
        machines["run_hours"].between(0, 24)
        & (machines["idle_hours"] >= 0)
        & (machines["idle_hours"] <= machines["run_hours"])
        & (machines["fuel_gal"] >= 0)
    )
    bad_rows = machines[~good].copy()
    bad_rows["reject_reason"] = "FAILED_VALIDATION"

    return machines[good], bad_rows


# ---------- 2. ENRICH ----------
def enrich(machines, dealers, oil):
    # left join: machines with an unknown dealer stay, so we can catch them
    # (an inner join would drop them without telling anyone)
    df = machines.merge(dealers, on="dealer_id", how="left")
    no_dealer = df[df["dealer_name"].isna()].copy()
    no_dealer["reject_reason"] = "UNKNOWN_DEALER"
    df = df[df["dealer_name"].notna()]

    # keep only the newest oil sample for each machine
    latest_oil = oil.sort_values("sample_date").drop_duplicates("serial", keep="last")
    df = df.merge(latest_oil, on="serial", how="left")
    for col in ["iron_ppm", "copper_ppm", "silicon_ppm"]:
        df[col] = df[col].fillna(0)

    return df, no_dealer


# ---------- 3. ANALYZE ----------
def get_status(row):
    # checked in order, so the worst problem wins
    if row["iron_ppm"] > 100 or row["silicon_ppm"] > 25:
        return "CRITICAL"       # engine wear or dirt in the oil
    if row["engine_hours"] > 1000 or row["copper_ppm"] > 40:
        return "SERVICE_DUE"
    if row["idle_pct"] > 0.40:
        return "HIGH_IDLE"      # burning fuel while doing nothing
    return "OK"


def analyze(df):
    # whole-column math, no loops
    df["idle_pct"] = (df["idle_hours"] / df["run_hours"]).fillna(0).round(3)
    df["co2_kg"] = (df["fuel_gal"] * CO2_PER_GALLON).round(1)
    df["idle_fuel_gal"] = (df["fuel_gal"] * df["idle_pct"]).round(1)

    # status needs several columns, so go row by row
    df["health_status"] = df.apply(get_status, axis=1)

    # one line per dealer
    summary = df.groupby(["dealer_name", "region"]).agg(
        machines=("serial", "nunique"),
        fuel_gal=("fuel_gal", "sum"),
        idle_fuel_gal=("idle_fuel_gal", "sum"),
        co2_kg=("co2_kg", "sum"),
        critical=("health_status", lambda s: (s == "CRITICAL").sum()),
    ).reset_index().round(1)

    return df, summary


# ---------- run all three steps ----------
def run_pipeline(machines, dealers, oil):
    rows_in = len(machines)

    machines, bad_rows = clean(machines)
    fleet, no_dealer = enrich(machines, dealers, oil)
    fleet, summary = analyze(fleet)
    rejects = pd.concat([bad_rows, no_dealer])

    alerts = fleet[fleet["health_status"] != "OK"]
    print(summary.to_string(index=False))
    print("\nALERTS:")
    print(alerts[["serial", "model", "dealer_name", "health_status"]].to_string(index=False))
    print("\nREJECTS:")
    print(rejects[["serial", "reject_reason"]].to_string(index=False))

    result = {
        "rows_in": rows_in,
        "rows_loaded": len(fleet),
        "rows_rejected": len(rejects),
        "alerts": len(alerts),
    }
    print(result)
    return fleet, summary, rejects, result


# ---------- AWS Lambda ----------
def lambda_handler(event, context):
    import boto3  # built into Lambda
    s3 = boto3.client("s3")

    bucket = event["Records"][0]["s3"]["bucket"]["name"]
    key = event["Records"][0]["s3"]["object"]["key"]  # e.g. raw/machines.csv

    def read(path):
        body = s3.get_object(Bucket=bucket, Key=path)["Body"].read()
        return pd.read_csv(io.BytesIO(body))

    def save(df, path):
        s3.put_object(Bucket=bucket, Key=path, Body=df.to_csv(index=False))

    fleet, summary, rejects, result = run_pipeline(
        read(key),
        read("reference/dealers.csv"),
        read("reference/oil_samples.csv"),
    )

    save(fleet, "processed/fleet_health.csv")
    save(summary, "processed/fleet_summary.csv")
    save(rejects, "rejects/rejected_rows.csv")
    return result


# ---------- run on my laptop ----------
if __name__ == "__main__":
    project = Path(__file__).resolve().parent.parent
    data = project / "data"
    out = project / "output"
    out.mkdir(exist_ok=True)

    fleet, summary, rejects, result = run_pipeline(
        pd.read_csv(data / "machines.csv"),
        pd.read_csv(data / "dealers.csv"),
        pd.read_csv(data / "oil_samples.csv"),
    )

    fleet.to_csv(out / "fleet_health.csv", index=False)
    summary.to_csv(out / "fleet_summary.csv", index=False)
    rejects.to_csv(out / "rejected_rows.csv", index=False)
    print(f"\nSaved results to {out}")
