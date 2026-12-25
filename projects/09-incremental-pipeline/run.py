"""Atomic publication of corrected receipts with out-of-order revisions and retries."""
from pathlib import Path
import random

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
OUT.mkdir(exist_ok=True)
CURRENT = (ROOT / "current.sql").read_text(encoding="utf-8")
GOLD = """SELECT site, business_day, SUM(units) AS units,
                 SUM(units * unit_cents) AS extended_cents, COUNT(*) AS receipts
          FROM silver GROUP BY site, business_day ORDER BY site, business_day"""


def batches():
    rng = random.Random(54531)
    events = []
    for event in range(1, 2801):
        day = rng.randint(1, 21)
        site = rng.choice(["West", "East", "Central"])
        sku = rng.randint(1, 150)
        units, cents = rng.randint(1, 19), rng.randint(5, 1200)
        arrival = (day - 1) // 7 + 1
        events.append((event, sku, site, day, units, cents, 1, 0, arrival))
        if rng.random() < 0.16:
            events.append((event, sku, site, day, units + 1, cents, 2, 0, 4))
            if rng.random() < 0.3:
                events.append((event, sku, site, day, units + 2, cents, 3, int(event % 2), 3))
        if event % 11 == 0:
            events.append((event, sku, site, day, units, cents, 1, 0, 4))
        if event % 40 == 0:
            events.append((event, sku, site, day, -10, cents, 4, 0, 4))
    fields = "event_id sku site business_day units unit_cents revision deleted batch_id".split()
    rows = pd.DataFrame(events, columns=fields)
    rows["row_id"] = range(1, len(rows) + 1)
    return rows


def publish(connection, incoming, interrupt=False):
    connection.register("incoming", incoming)
    connection.execute("BEGIN TRANSACTION")
    try:
        # Detect collisions before deduplication, including within the incoming batch.
        collision = connection.execute("""
            WITH observed AS (
                SELECT * FROM incoming UNION ALL
                SELECT * FROM bronze WHERE row_id IN (SELECT row_id FROM incoming)
            )
            SELECT row_id FROM observed
            GROUP BY row_id
            HAVING COUNT(DISTINCT (event_id, sku, site, business_day, units,
                                   unit_cents, revision, deleted, batch_id)) > 1
        """).fetchone()
        if collision:
            raise ValueError("Source row ID reused with a changed payload")
        connection.execute("INSERT OR IGNORE INTO bronze SELECT * FROM incoming")
        conflict = connection.execute("""
            SELECT event_id, revision FROM bronze
            GROUP BY event_id, revision
            HAVING COUNT(DISTINCT (sku, site, business_day, units, unit_cents, deleted)) > 1
            """).fetchone()
        if conflict:
            raise ValueError("Conflicting payload for the same event revision")
        # Refresh the affected keys only. Keep all versions for audit and time travel.
        connection.execute("DELETE FROM silver WHERE event_id IN (SELECT event_id FROM incoming)")
        connection.execute(f"""INSERT INTO silver SELECT * FROM ({CURRENT}) AS latest
                            WHERE event_id IN (SELECT event_id FROM incoming)""")
        if interrupt:
            raise InterruptedError("Simulated failure after refreshing detail")
        connection.execute("CREATE OR REPLACE TABLE gold AS " + GOLD)
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise
    finally:
        connection.unregister("incoming")


def reference(rows):
    # Independent row-wise fold over full history without SQL or window functions.
    latest = {}
    for entry in rows.itertuples():
        if entry.units <= 0 or entry.unit_cents < 0:
            continue
        prev = latest.get(entry.event_id)
        if prev is None or entry.revision > prev.revision:
            latest[entry.event_id] = entry
    return sorted((r.event_id, r.sku, r.site, r.business_day, r.units, r.unit_cents, r.revision)
                  for r in latest.values() if not r.deleted)


def state(connection):
    return tuple(connection.execute("SELECT * FROM " + table + " ORDER BY ALL").fetchall()
                 for table in ("bronze", "silver", "gold"))


def main():
    raw = batches()
    checks = []
    with duckdb.connect() as db:
        db.execute("CREATE TABLE bronze AS SELECT * FROM raw WHERE false")
        db.execute("ALTER TABLE bronze ADD PRIMARY KEY(row_id)")
        db.execute("CREATE TABLE silver AS " + CURRENT)
        for batch, part in raw.groupby("batch_id"):
            if batch == 4:
                before = state(db)
                try:
                    publish(db, part, interrupt=True)
                except InterruptedError:
                    assert before == state(db)
                else:
                    raise AssertionError("Failure injection did not run")
            publish(db, part)
            recorded = state(db)
            publish(db, part)
            assert recorded == state(db)
            expected = reference(raw[raw.batch_id <= batch])
            assert recorded[1] == expected
            total = sum(r[4] * r[5] for r in expected)
            assert total == sum(row[3] for row in recorded[2])
            checks.append(dict(batch=batch, raw=len(recorded[0]), accepted=len(expected),
                               total_cents=total, idempotent=True))
        fresh = raw.iloc[:1].assign(row_id=len(raw) + 1)
        for conflict in (fresh.assign(units=555), raw.iloc[:1].assign(units=555),
                         pd.concat([fresh, fresh.assign(event_id=9800)])):
            try:
                publish(db, conflict)
            except ValueError:
                assert state(db) == recorded
            else:
                raise AssertionError("Conflicting input reached the reporting table")
        db.execute(GOLD).df().astype({"units": "int64", "extended_cents": "int64"}).to_csv(
            OUT / "daily_receipts.csv", index=False)
    raw[raw.event_id <= 50].to_csv(OUT / "sample_input.csv", index=False)
    pd.DataFrame(checks).to_csv(OUT / "checkpoints.csv", index=False)
    print(checks, "Rejected rows:", int((raw.units <= 0).sum()))


if __name__ == "__main__":
    main()
