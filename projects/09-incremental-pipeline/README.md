# Replaying corrected warehouse receipts

**Synthetic receipts · DuckDB · Spark SQL · Transaction recovery**

The final batch increased the value of receipts by **$2,019.85** while the count stayed at **2,737**. A dashboard that checks only row counts would miss that change. Publish totals and revision counts alongside the refresh checkpoint.

![Input records and live receipts after each batch](results/decision.png)

## Data contract

A row ID identifies a single delivery from the source. An event ID and revision identify a full business payload. Duplicate deliveries are safe. Reusing an ID with different content aborts the transaction. Each batch appends to the bronze history and recalculates only affected event IDs in silver. The latest valid revision wins, including when a deletion arrives before an older update. The gold view reports daily quantities and extended cost by site. All values use integer cents.

| Batch | Input rows to date | Current receipts | Current value |
|---|---:|---:|---:|
| 1 | 941 | 941 | $57,009.13 |
| 2 | 1,872 | 1,872 | $110,846.96 |
| 3 | 2,926 | 2,737 | $163,934.98 |
| 4 | 3,719 | 2,737 | $165,954.83 |

[Checkpoint ledger](results/checkpoints.csv) · [Site-day totals](results/daily_receipts.csv) · [Sample revisions](results/sample_input.csv)

## Failure drills

- Interrupt batch four between the detail update and the aggregate rebuild. Verify the prior state of all three tables after rollback, then replay the batch.
- Replay each successful batch and compare every table to the committed snapshot.
- Inject three conflicts covering a revised payload under a new source ID, reuse of an existing ID and a collision within a single batch. Verify rollback in each case.
- Keep 70 invalid negative-quantity rows in raw history and exclude them from the valid revision ranking. Compare every current record and total to a separate Python fold.

## Reproduce

Run `python -m pip install -r requirements.txt` and `python run.py` in this folder. For an independent local Spark comparison, install `pyspark==3.5.6` and run `python check_spark.py` with Java 11. Both engines use [the same SQL](current.sql) and agree on all 2,737 active receipt records. The [Spark notebook](spark_receipts.ipynb) includes the generator and query for a prepared Spark session.

Transactions and interruption testing run in DuckDB. Spark verifies the current-state transformation on the entire simulated feed. A managed Fabric deployment would require separate validation of storage, permissions, orchestration and refresh behavior.
