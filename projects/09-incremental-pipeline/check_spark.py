"""Reconcile the same current-state SQL in Spark and DuckDB using in-memory values."""
import json
import os

from pyspark.sql import SparkSession
from run import CURRENT, batches, reference


def verify(spark):
    rows = batches()
    # Local values only; no distributed file system or credentials are required.
    values = []
    for row in rows.itertuples(index=False):
        values.append("(" + ",".join(repr(value) for value in row) + ")")
    table = ", ".join(rows.columns)
    spark.sql(f"CREATE OR REPLACE TEMP VIEW bronze AS SELECT * FROM VALUES "
              + ", ".join(values) + f" AS source({table})")
    actual = spark.sql(CURRENT).orderBy("event_id").collect()
    assert [tuple(row) for row in actual] == reference(rows)
    return {"engine": spark.version, "current_receipts": len(actual),
            "total_cents": sum(row.units * row.unit_cents for row in actual)}


if __name__ == "__main__":
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    spark = (SparkSession.builder.master("local[2]").appName("ReceiptReplay")
             .config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "4")
             .getOrCreate())
    try:
        print(json.dumps(verify(spark)))
    finally:
        spark.stop()
