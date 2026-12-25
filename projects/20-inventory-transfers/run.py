"""Reconcile internal transfers with SQLite and verify against independent FIFO queues."""
from collections import defaultdict, deque, namedtuple
from contextlib import closing
import csv
from pathlib import Path
from random import Random
import sqlite3

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
CUTS = [("close", 240, 240), ("revised", 240, 312),
        ("review", 312, 312), ("verified", 312, 384)]
Event = namedtuple("Event", "id kind ref lot site qty h posted")
SITES = ("Brook", "Cove", "Glen", "Mesa")


def simulate():
    rng = Random(20031)
    stock = {(site, f"P{i}", lot): (1200, price + 110*j + 35*(lot == "B"))
             for j, site in enumerate(SITES) for i, price in enumerate((845, 1550, 2860, 4850, 9200))
             for lot in "AB"}
    transfers = {"T001": ("Brook", "Cove", "P1", 24), "T002": ("Glen", "Mesa", "P3", 24),
                 "T003": ("Cove", "Glen", "P0", 36)}
    plan = {("T001", "A"): 40, ("T001", "B"): 15, ("T002", "A"): 20, ("T003", "A"): 20}
    events = []

    def add(kind, ref, lot, qty, h, delay=0, site=None):
        site = site or transfers[ref][int(kind == "receive")]
        events.append(Event(len(events)+1, kind, ref, lot, site, qty, h, h+delay))

    # Witnesses for excess before a new dispatch, two lots, ties and cutoff boundaries.
    add("send", "T001", "A", 10, 204)
    add("receive", "T001", "A", 14, 210, 1)
    add("send", "T001", "A", 20, 226)
    add("receive", "T001", "A", 2, 228, 13)
    add("receive", "T001", "A", 4, 245, 5)
    add("send", "T001", "B", 8, 214)
    add("receive", "T001", "B", 3, 221)
    add("receive", "T001", "B", 2, 240, 72)
    add("send", "T002", "A", 20, 216)
    add("receive", "T002", "A", 3, 216)
    add("receive", "T002", "A", 17, 246)
    add("send", "T003", "A", 12, 180)
    add("send", "T003", "A", 8, 198)
    add("receive", "T003", "A", 15, 207, 1)
    add("receive", "T003", "A", 3, 211, 9)
    add("receive", "T001", "Z", 5, 217)
    add("receive", "T001", "A", 4, 231, site="Mesa")
    add("receive", "T999", "A", 3, 233, site="Cove")
    for i in range(4, 101):
        ref = f"T{i:03}"
        a, b = rng.sample(SITES, 2)
        transfers[ref] = (a, b, f"P{rng.randrange(5)}", rng.choice((24, 36, 48)))
        start = rng.randint(10, 292)
        for lot in ("AB" if rng.random() < .65 else "A"):
            quantity = rng.randint(24, 72)
            plan[ref, lot] = quantity
            sent = quantity - (rng.randint(2, 10) if rng.random() < .25 else 0)
            first = rng.randint(8, sent-5)
            for h, units in [(start, first), (start+rng.randint(6, 34), sent-first)]:
                add("send", ref, lot, units, h)
                if rng.random() < .12:
                    continue
                arrived = h + rng.randint(12, 54)
                part = rng.randint(1, units-1)
                add("receive", ref, lot, part, arrived, rng.randint(0, 48))
                if rng.random() < .86:
                    add("receive", ref, lot, units-part, arrived+rng.randint(1, 20), rng.randint(0, 72))
    return stock, transfers, plan, events


def calculate(db, stock, transfers, plan, events, cuts):
    tables = {
        "stock": ("site sku lot opening unit_cents", [(*k, *v) for k, v in stock.items()]),
        "transfers": ("ref origin destination sku sla_h", [(k, *v) for k, v in transfers.items()]),
        "plan": ("ref lot ordered", [(*k, v) for k, v in plan.items()]),
        "events": (" ".join(Event._fields), events),
        "cutoffs": ("snapshot as_of known", cuts),
    }
    for name, (columns, rows) in tables.items():
        names = columns.split()
        db.execute(f"CREATE TABLE {name} ({','.join(names)})")
        db.executemany(f"INSERT INTO {name} VALUES ({','.join('?' for _ in names)})", rows)
    db.executescript((ROOT / "reconcile.sql").read_text(encoding="utf-8"))


def oracle(db, data, snapshot, as_of, known):
    """Consume each receipt immediately from a Python queue without cumulative windows."""
    stock, transfers, plan, events = data
    positions = {k: [n, n*p, n, n*p, 0, 0] for k, (n, p) in stock.items()}
    waiting = defaultdict(deque)
    remaining, matched, held = {}, {}, {}
    eligible = [e for e in events if e.h <= as_of and e.posted <= known]
    for e in sorted(eligible, key=lambda e: (e.h, e.kind != "send", e.id)):
        key = e.ref, e.lot
        if e.ref not in transfers:
            held[e.id] = ("unknown transfer", e.qty)
            continue
        src, dst, sku, sla = transfers[e.ref]
        if key not in plan:
            held[e.id] = ("unplanned lot", e.qty)
            continue
        if e.site != (src if e.kind == "send" else dst):
            held[e.id] = ("wrong site", e.qty)
            continue
        origin, dest = (src, sku, e.lot), (dst, sku, e.lot)
        price = stock[origin][1]
        q = waiting[key]
        if e.kind == "send":
            remaining[e.id] = e.qty
            q.append(e.id)
            for k, amount in enumerate((-e.qty, -e.qty*price, e.qty, e.qty*price), 2):
                positions[origin][k] += amount
            continue
        claim = e.qty
        while claim and q:
            shipment = q[0]
            amount = min(claim, remaining[shipment])
            matched[shipment, e.id] = amount
            remaining[shipment] -= amount
            claim -= amount
            positions[dest][2] += amount
            positions[dest][3] += amount*price
            positions[origin][4] -= amount
            positions[origin][5] -= amount*price
            if not remaining[shipment]:
                q.popleft()
        if claim:
            held[e.id] = ("excess claim", claim)

    def query(sql):
        return sorted(db.execute(sql + " WHERE snapshot=?", (snapshot,)))

    assert query("SELECT dispatch,receipt,units FROM matches") == sorted((*k, v) for k, v in matched.items())
    assert query("SELECT id,issue,held FROM exceptions") == sorted((i, *v) for i, v in held.items())
    assert query("SELECT * FROM positions") == sorted((snapshot, *k, *v) for k, v in positions.items())
    assert sum(e.qty for e in eligible if e.kind == "receive") == sum(matched.values()) + sum(v[1] for v in held.values())
    assert min(min(row) for row in positions.values()) >= 0
    for sku, lot in {(k[1], k[2]) for k in positions}:
        totals = [sum(col) for col in zip(*(positions[s, sku, lot] for s in SITES))]
        assert totals[0] == totals[2]+totals[4] and totals[1] == totals[3]+totals[5]
    expected = []
    for e in eligible:
        if e.kind == "send":
            src, dst, sku, sla = transfers[e.ref]
            n = remaining[e.id]
            price = stock[src, sku, e.lot][1]
            due = n if e.h+sla < as_of else 0
            expected.append((snapshot, e.ref, e.lot, e.id, src, dst, sku, e.h, as_of-e.h, sla,
                             e.qty, e.qty-n, n, price, n*price, due, due*price))
    assert query("SELECT * FROM layers") == sorted(expected)
    amounts, lateness, units = defaultdict(int), defaultdict(int), defaultdict(int)
    for row in expected:
        if row[-1]:
            ref = row[1]
            amounts[ref] += row[-1]
            units[ref] += row[-2]
            lateness[ref] = max(lateness[ref], row[8]-row[9])
    by_value = sorted(amounts, key=lambda ref: (-amounts[ref], ref))
    by_age = sorted(amounts, key=lambda ref: (-lateness[ref], ref))
    assert query("SELECT * FROM queue") == sorted(
        (snapshot, ref, *transfers[ref][:3], lateness[ref], units[ref], amounts[ref],
         rank, by_age.index(ref)+1) for rank, ref in enumerate(by_value, 1))
    lot_totals = query("SELECT * FROM by_lot")
    assert len(lot_totals) == len(plan)
    for _, ref, lot, ordered, unsent, received, transit in lot_totals:
        assert plan[ref, lot] == ordered == unsent + received + transit and unsent >= 0
        ids = [e.id for e in eligible if e.kind == "send" and (e.ref, e.lot) == (ref, lot)]
        assert transit == sum(remaining[i] for i in ids)
        assert received == sum(n for (d, r), n in matched.items() if d in ids)


def audit(db, data):
    events = data[-1]
    assert len({e.id for e in events}) == len(events)
    assert all(e.qty > 0 and 0 <= e.posted-e.h <= 72 for e in events)
    assert all(e.h == e.posted for e in events if e.kind == "send")
    for cut in CUTS:
        oracle(db, data, *cut)
        name, h, k = cut
        # Remove future information and reverse insertion order, including tied events.
        prefix = [e for e in reversed(events) if e.h <= h and e.posted <= k]
        with closing(sqlite3.connect(":memory:")) as other:
            calculate(other, *data[:-1], prefix, [cut])
            for table in ("layers", "positions", "matches", "by_lot", "exceptions", "queue"):
                sql = f"SELECT * FROM {table} WHERE snapshot=?"
                assert sorted(db.execute(sql, (name,))) == sorted(other.execute(sql, (name,)))
    assert db.execute("SELECT held FROM exceptions WHERE id=2 AND snapshot='close'").fetchone() == (4,)
    assert db.execute("SELECT overdue_units FROM layers WHERE dispatch=9 AND snapshot='close'").fetchone() == (0,)
    assert list(db.execute("SELECT units FROM matches WHERE receipt=14 AND snapshot='review' ORDER BY dispatch")) == [(12,), (3,)]
    for name, a, b in [("close", 20, 5), ("revised", 18, 3), ("review", 14, 3)]:
        assert list(db.execute("SELECT open_units FROM layers WHERE dispatch IN (3,6) AND snapshot=? ORDER BY dispatch", (name,))) == [(a,), (b,)]


def report(db):
    for table, order in {"transfers": "ref", "plan": "ref,lot", "events": "id", "stock": "site,sku,lot",
                         "layers": "snapshot,dispatch", "matches": "snapshot,dispatch,receipt",
                         "exceptions": "snapshot,id", "positions": "snapshot,site,sku,lot",
                         "by_lot": "snapshot,ref,lot", "queue": "snapshot,value_rank"}.items():
        cursor = db.execute(f"SELECT * FROM {table} ORDER BY {order}")
        with (OUT / f"{table}.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(col[0] for col in cursor.description)
            writer.writerows(cursor)
    totals = []
    for name, h, k in CUTS:
        flow = db.execute("""SELECT SUM(sent),SUM(received),SUM(open_units),SUM(open_cents),
                            SUM(overdue_units),SUM(overdue_cents) FROM layers WHERE snapshot=?""", (name,)).fetchone()
        count, = db.execute("SELECT COUNT(*) FROM queue WHERE snapshot=?", (name,)).fetchone()
        totals.append((name,h,k,*flow,count))
    with (OUT / "summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("snapshot as_of known sent received open_units open_cents overdue_units overdue_cents overdue_refs".split())
        writer.writerows(totals)
    # Freeze both lists before looking up late postings. A cleared reference stays in its slot.
    choices = {rule: list(db.execute(f"""SELECT ref,origin,destination,max_hours_late,overdue_cents
               FROM queue WHERE snapshot='review' ORDER BY {rule}_rank LIMIT 5"""))
               for rule in ("value", "age")}
    revised = dict(db.execute("SELECT ref,overdue_cents FROM queue WHERE snapshot='verified'"))
    with (OUT / "calls.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("rule rank ref origin destination max_hours_late review_cents verified_cents".split())
        for rule, rows in choices.items():
            assert len(rows) == 5
            for rank, row in enumerate(rows, 1):
                assert 0 <= revised.get(row[0], 0) <= row[-1]
                writer.writerow((rule, rank, *row, revised.get(row[0], 0)))
    print((OUT / "summary.csv").read_text(encoding="utf-8"))
    return choices, revised


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable checks")
    OUT.mkdir(exist_ok=True)
    with closing(sqlite3.connect(":memory:")) as db:
        data = simulate()
        calculate(db, *data, CUTS)
        audit(db, data)
        choices, revised = report(db)
        from chart import draw
        draw(OUT / "decision.png", choices, revised)
