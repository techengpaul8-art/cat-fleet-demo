# AWS proof screenshots

## S3 bucket after a run
Lambda created `processed/` and `rejects/` automatically after `machines.csv` landed in `raw/`.

![S3 bucket folders](2-s3-folders.png)

## CloudWatch run log
Each run logs its data-quality counts: `rows_in: 9, rows_loaded: 5, rows_rejected: 3`.

![CloudWatch run log](3-cloudwatch-run.png)
