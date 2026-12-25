"""Test an inventory reconciliation against separately maintained physical balances."""
import random
import sqlite3
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
OUT.mkdir(exist_ok=True)
CUTOFF = 60
SITES = ("East", "Central", "West")
FAMILIES = ("Packing", "Motors", "Seals", "Bearings")


def generate():
    rng = random.Random(7202)
    events, counts = [], []
    physical = defaultdict(int)
    for item in range(80):
        sku = f"S{item + 1:03}"
        cost = rng.randint(200, 8500)
        for site in SITES:
            opening = rng.randint(70, 160)
            events.append((0, 0, f"Open-{sku}-{site}", sku, site, "Free", opening, "Open"))
            physical[sku, site, "Free"] = opening
        for day in range(1, CUTOFF + 4):
            for round_id in range(rng.randint(1, 4)):
                site = rng.choice(SITES)
                ref = f"{sku}-{day:02}-{round_id}"
                op = rng.choices(["Receipt", "Ship", "Transfer", "Hold", "Release", "Return"],
                                 [23, 38, 13, 10, 9, 7])[0]
                source = "Hold" if op == "Release" else "Free"
                qty = rng.randint(1, 10)
                posted = day + rng.choices([0, 1, 3, 8], [80, 10, 6, 4])[0]
                legs = []
                if op in ("Receipt", "Return"):
                    legs.append((site, "Free" if op == "Receipt" else "Hold", qty))
                else:
                    qty = min(qty, physical[sku, site, source])
                    if not qty:
                        continue
                    legs.append((site, source, -qty))
                    if op == "Transfer":
                        target = rng.choice([s for s in SITES if s != site])
                        legs.append((target, "Free", qty))
                    elif op in ("Hold", "Release"):
                        legs.append((site, "Hold" if op == "Hold" else "Free", qty))
                for location, state, change in legs:
                    events.append((day, posted, ref, sku, location, state, change, op))
                    physical[sku, location, state] += change
            if day == CUTOFF:
                for location in SITES:
                    actual = sum(physical[sku, location, status] for status in ("Free", "Hold"))
                    discrepancy = rng.choice([-3, -1, 2, 5]) if rng.random() < 0.09 else 0
                    counts.append((sku, location, FAMILIES[item % 4], cost, actual,
                                   max(0, actual + discrepancy)))
    return pd.DataFrame(events, columns="effective posted ref sku site state delta op".split()), pd.DataFrame(
        counts, columns="sku site family cost_cents truth counted".split())


def main():
    ledger, counts = generate()
    paired = ledger[ledger.op.isin(["Transfer", "Hold", "Release"])].groupby("ref")
    assert paired.size().eq(2).all() and paired.delta.sum().eq(0).all()
    assert (ledger.effective > CUTOFF).any() and (ledger.posted >= ledger.effective).all()
    with sqlite3.connect(":memory:") as db:
        ledger.to_sql("ledger", db, index=False)
        counts.drop(columns="truth").to_sql("counts", db, index=False)
        query = (ROOT / "reconcile.sql").read_text(encoding="utf-8")
        audit = pd.read_sql_query(query, db, params={"asof": CUTOFF})
    validated = audit.merge(counts[["sku", "site", "truth"]], validate="one_to_one")
    assert len(validated) == len(counts) == 240
    assert validated.final_book.equals(validated.truth)
    assert (audit.available + audit.hold).equals(audit.final_book)
    assert audit[["available", "hold"]].min().min() >= 0
    assert set(audit.action) == {"Recount", "Clear", "Posting lag"}
    audit.to_csv(OUT / "reconciliation.csv", index=False)
    ledger[ledger.sku == "S001"].to_csv(OUT / "sample_ledger.csv", index=False)
    print(len(ledger), "entries;", audit.initial_gap.ne(0).sum(), "initial gaps")
    print(audit.groupby("action").agg(rows=("sku", "size"), exposure=("exposure_cents", "sum")))
    print(audit.head(3).to_string(index=False))


if __name__ == "__main__":
    main()
