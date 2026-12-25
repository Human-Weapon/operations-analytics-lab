"""Synthetic hourly partitions, delivery failures and an independent scoring oracle."""
from dataclasses import dataclass, replace
from random import Random

from warehouse import SCHEMA


HOURS = range(6, 18)
CHECKS = (10, 25, 40, 55)
ARRIVAL = {"picks": 3, "catalog": 5, "labor": 6}


@dataclass(frozen=True)
class Delivery:
    hour: int
    minute: int
    feed: str
    schema: dict
    rows: list


def generate():
    rng = Random(18027)
    clean = {}
    for hour in HOURS:
        picks = [dict(job_id=i, sku=rng.randint(1, 12), units=rng.randint(1, 8),
                      state=rng.choice(["shipped"] * 9 + ["void"]),
                      elapsed_s=rng.randint(30, 230), audit_code="ok")
                 for i in range(1, 97)]
        catalog = [dict(sku=i, unit_cents=125 * i + 10 * hour, fragile=int(i % 3 == 1))
                   for i in range(1, 13)]
        labor = [dict(worker=i, role="pick" if i <= 6 else "pack", minutes=rng.randint(40, 60))
                 for i in range(1, 9)]
        # A deterministic witness for filter, join and threshold perturbations.
        picks[0].update(state="shipped", sku=1, units=6, elapsed_s=219)
        tables = {"picks": picks, "catalog": catalog, "labor": labor}
        clean[hour] = {f: Delivery(hour, ARRIVAL[f], f, SCHEMA[f], rows)
                       for f, rows in tables.items()}
    return clean


def edit_first(batch, **fields):
    return replace(batch, rows=[batch.rows[0] | fields, *batch.rows[1:]])


def corrupt(batch, fault):
    if fault == "renamed price":
        schema = {("price_cents" if k == "unit_cents" else k): v
                  for k, v in batch.schema.items()}
        return replace(batch, schema=schema,
                       rows=[dict(sku=r["sku"], price_cents=r["unit_cents"], fragile=r["fragile"])
                             for r in batch.rows])
    if fault == "duration as text":
        return replace(batch, schema=batch.schema | {"elapsed_s": "TEXT"},
                       rows=[r | {"elapsed_s": f"{r['elapsed_s']}s"} for r in batch.rows])
    if fault == "short extract":
        return replace(batch, rows=batch.rows[:-10])
    fields = {
        "invalid state": dict(state="pending"), "duplicate key": dict(sku=2),
        "orphan SKU": dict(sku=999), "negative minutes": dict(minutes=-1),
        "negative units": dict(units=-6), "null audit tag": dict(audit_code=None),
    }
    return edit_first(batch, **fields[fault])


# Fault labels and repair times are used by the fixture and the audit only.
INCIDENTS = {
    (7, "catalog"): ("renamed price", 32),
    (8, "labor"): ("late", 42),
    (9, "picks"): ("invalid state", 21),
    (10, "catalog"): ("duplicate key", 38),
    (11, "picks"): ("orphan SKU", 17),
    (13, "picks"): ("duration as text", 27),
    (14, "picks"): ("short extract", 47),
    (14, "labor"): ("negative minutes", 33),
    (15, "catalog"): ("late", 15),
    (15, "picks"): ("negative units", 36),
    (16, "picks"): ("null audit tag", 25),
}


def shipments(clean):
    events = []
    for h, feeds in clean.items():
        for f, batch in feeds.items():
            if (h, f) not in INCIDENTS:
                events.append(batch)
                continue
            fault, repair = INCIDENTS[h, f]
            if fault != "late":
                events.append(corrupt(batch, fault))
            events.append(replace(batch, minute=repair))
    return sorted(events, key=lambda e: (e.hour, e.minute, e.feed))


def reference(feeds):
    """Separate nested-loop implementation, including SQL inner-join multiplicity."""
    done = [r for r in feeds["picks"].rows if r["state"] == "shipped"]
    units = sum(r["units"] for r in done)
    value = fragile = 0
    for job in done:
        for item in feeds["catalog"].rows:
            if job["sku"] == item["sku"]:
                value += job["units"] * item["unit_cents"]
                if item["fragile"]:
                    fragile += job["units"]
    minutes = sum(r["minutes"] for r in feeds["labor"].rows if r["role"] == "pick")
    return {"flow.jobs": len(done), "flow.units": units,
            "flow.slow_jobs": sum(r["elapsed_s"] > 180 for r in done),
            "stock.value_cents": value, "stock.fragile_units": fragile,
            "labor_board.minutes": minutes, "labor_board.uph_x100": units * 6000 // minutes}
