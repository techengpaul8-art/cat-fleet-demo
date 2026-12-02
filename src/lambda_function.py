"""
Cat Fleet Health Pipeline (Helios-style demo) - lite version

S3 raw/machines.csv  --trigger-->  Lambda (Pandas)
   + reference/dealers.csv      (dealer master)
   + reference/oil_samples.csv  (oil sample lab results)
-> processed/fleet_health.csv, processed/fleet_summary.csv, rejects/rejected_rows.csv

Also runs locally:  python src/lambda_function.py   (reads data/, writes output/)

NOTE: wear-metal and idle thresholds below are demo values, not official Cat limits.
"""
import io
from pathlib import Path

import pandas as pd

CO2_KG_PER_GAL_DIESEL = 10.18   # EPA estimate for burning 1 gallon of diesel


def health_status(row):
    """Business rules -> one status per machine (worst condition wins)."""
    if row["iron_ppm"] > 100 or row["silicon_ppm"] > 25:
        return "CRITICAL"          # wear metals / dirt in oil
    if row["engine_hours"] > 1000 or row["copper_ppm"] > 40:
        return "SERVICE_DUE"
    if row["idle_pct"] > 0.40:
        return "HIGH_IDLE"         # wasting fuel, extra CO2
    return "OK"


def process(machines, dealers, oil):
    """All the Pandas logic. Returns (fleet, summary, rejects)."""
    # 1. Remove duplicate readings (same machine, same day)
    # .copy() -> work on an independent DataFrame (avoids SettingWithCopyWarning)
    machines = machines.drop_duplicates(subset=["serial", "reading_ts"]).copy()

    # 2. Missing values: fuel -> median for that model (a haul truck burns far more than an excavator)
    machines["fuel_gal"] = machines["fuel_gal"].fillna(
        machines.groupby("model")["fuel_gal"].transform("median")
    )
    machines["idle_hours"] = machines["idle_hours"].fillna(0)

    # 3. Validate physical rules
    valid_mask = (
        (machines["run_hours"].between(0, 24))
        & (machines["idle_hours"] >= 0)
        & (machines["idle_hours"] <= machines["run_hours"])
        & (machines["fuel_gal"] >= 0)
    )
    invalid = machines[~valid_mask].assign(reject_reason="FAILED_VALIDATION")
    valid = machines[valid_mask]

    # 4. LEFT join dealer master -> catch orphans instead of silently dropping them
    merged = pd.merge(valid, dealers, on="dealer_id", how="left")
    orphans = merged[merged["dealer_name"].isna()].assign(reject_reason="UNKNOWN_DEALER")
    fleet = merged[merged["dealer_name"].notna()].copy()

    # 5. Latest oil sample per machine, then LEFT join
    latest_oil = oil.sort_values("sample_date").drop_duplicates(subset="serial", keep="last")
    fleet = pd.merge(fleet, latest_oil, on="serial", how="left")
    metals = ["iron_ppm", "copper_ppm", "silicon_ppm"]
    fleet[metals] = fleet[metals].fillna(0)

    # 6. Derived metrics (vectorized)
    fleet["idle_pct"] = (fleet["idle_hours"] / fleet["run_hours"]).fillna(0).round(3)
    fleet["co2_kg"] = (fleet["fuel_gal"] * CO2_KG_PER_GAL_DIESEL).round(1)
    fleet["idle_fuel_gal"] = (fleet["fuel_gal"] * fleet["idle_pct"]).round(1)

    # 7. Health rule uses several columns -> apply row-wise
    fleet["health_status"] = fleet.apply(health_status, axis=1)

    # 8. Fleet summary per dealer
    summary = (
        fleet.groupby(["dealer_name", "region"])
             .agg(machines=("serial", "nunique"),
                  fuel_gal=("fuel_gal", "sum"),
                  idle_fuel_gal=("idle_fuel_gal", "sum"),
                  co2_kg=("co2_kg", "sum"),
                  critical=("health_status", lambda s: (s == "CRITICAL").sum()))
             .reset_index()
             .round(1)
    )

    rejects = pd.concat([invalid, orphans])
    return fleet, summary, rejects


def print_report(rows_in, fleet, summary, rejects):
    print(summary.to_string(index=False))
    alerts = fleet[fleet["health_status"] != "OK"][["serial", "model", "dealer_name", "health_status"]]
    print("\nALERTS:\n" + alerts.to_string(index=False))
    print("\nREJECTS:\n" + rejects[["serial", "reject_reason"]].to_string(index=False))
    result = {
        "rows_in": rows_in,
        "rows_loaded": len(fleet),
        "rows_rejected": len(rejects),
        "alerts": len(alerts),
    }
    print(result)
    return result


# ---------------- AWS Lambda ----------------
def lambda_handler(event, context):
    import boto3                      # available in Lambda by default
    s3 = boto3.client("s3")

    def read_csv(bucket, key):
        obj = s3.get_object(Bucket=bucket, Key=key)
        return pd.read_csv(io.BytesIO(obj["Body"].read()))

    def write_csv(df, bucket, key):
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        s3.put_object(Bucket=bucket, Key=key, Body=buf.getvalue())

    bucket = event["Records"][0]["s3"]["bucket"]["name"]
    key = event["Records"][0]["s3"]["object"]["key"]          # raw/machines.csv

    machines = read_csv(bucket, key)
    dealers = read_csv(bucket, "reference/dealers.csv")
    oil = read_csv(bucket, "reference/oil_samples.csv")

    fleet, summary, rejects = process(machines, dealers, oil)

    write_csv(fleet, bucket, "processed/fleet_health.csv")
    write_csv(summary, bucket, "processed/fleet_summary.csv")
    write_csv(rejects, bucket, "rejects/rejected_rows.csv")

    return print_report(len(machines), fleet, summary, rejects)


# ---------------- Local run ----------------
if __name__ == "__main__":
    ROOT = Path(__file__).resolve().parent.parent      # project root
    DATA, OUT = ROOT / "data", ROOT / "output"
    OUT.mkdir(exist_ok=True)

    machines = pd.read_csv(DATA / "machines.csv")
    dealers = pd.read_csv(DATA / "dealers.csv")
    oil = pd.read_csv(DATA / "oil_samples.csv")
    fleet, summary, rejects = process(machines, dealers, oil)
    print_report(len(machines), fleet, summary, rejects)

    fleet.to_csv(OUT / "fleet_health.csv", index=False)
    summary.to_csv(OUT / "fleet_summary.csv", index=False)
    rejects.to_csv(OUT / "rejected_rows.csv", index=False)
    print(f"\nOutput written to {OUT}")
