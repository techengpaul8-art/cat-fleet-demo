# Cat Fleet Health Pipeline (Helios-style demo)

A small serverless data pipeline that cleans, validates and enriches construction-equipment telemetry with Python and Pandas on AWS.

## Architecture

```
machines.csv ──> S3 raw/ ──(S3 PUT trigger, prefix raw/, suffix .csv)──> AWS Lambda (Python 3.12 + Pandas layer)
                                                                              │
                     S3 reference/dealers.csv, oil_samples.csv ───────────────┤
                                                                              ├──> S3 processed/fleet_health.csv
                                                                              ├──> S3 processed/fleet_summary.csv
                                                                              ├──> S3 rejects/rejected_rows.csv
                                                                              └──> CloudWatch Logs (run metrics)
```

## What the pipeline does

1. **Deduplicates** readings on serial + timestamp
2. **Fills missing values**: fuel with the median *per machine model* (a 797F haul truck burns ~20x an excavator)
3. **Validates** physical rules (run hours 0–24, idle ≤ run, no negatives) and sends failures to `rejects/` with a reason
4. **Left-joins the dealer master** so machines with unknown dealers are caught as orphans, not silently dropped
5. **Joins the latest oil sample** per machine (iron, copper, silicon ppm)
6. **Derives metrics**: idle %, idle fuel, CO₂ (10.18 kg per gallon of diesel, EPA)
7. **Assigns a health status**: CRITICAL / SERVICE_DUE / HIGH_IDLE / OK
8. **Summarizes per dealer**: fuel, idle fuel, CO₂, critical machines

## Result on sample data

`{'rows_in': 9, 'rows_loaded': 5, 'rows_rejected': 3, 'alerts': 5}`

## Proof it runs on AWS

**S3 bucket:** Lambda created `processed/` and `rejects/` after `machines.csv` landed in `raw/`

![S3 bucket folders](screenshots/2-s3-folders.png)

**CloudWatch run log:** `rows_in: 9, rows_loaded: 5, rows_rejected: 3`

![CloudWatch run log](screenshots/3-cloudwatch-run.png)

## Project structure

```
cat-fleet-demo/
├── src/
│   ├── lambda_function.py   # pipeline: runs in AWS Lambda and locally
│   └── pandas_demo.py       # Pandas essentials walkthrough
├── data/                    # synthetic sample data
│   ├── machines.csv
│   ├── dealers.csv
│   └── oil_samples.csv
├── output/                  # local run results (git-ignored)
├── screenshots/             # AWS proof: S3, Lambda, CloudWatch
├── requirements.txt
└── README.md
```

## Run locally

```
pip install -r requirements.txt
python src/lambda_function.py   # full pipeline -> writes to output/
python src/pandas_demo.py       # Pandas essentials walkthrough
```

## Tech

Python, Pandas, AWS S3, AWS Lambda (AWSSDKPandas layer), IAM, CloudWatch, AWS CLI

## Production next steps

Kinesis for real-time ingestion, dealer master from RDS, load into Snowflake with Snowpipe + MERGE, least-privilege IAM, dead-letter queue, CI/CD (Jenkins / GitLab CI).

> Thresholds are demo values, not official Caterpillar limits. Sample data is synthetic.
