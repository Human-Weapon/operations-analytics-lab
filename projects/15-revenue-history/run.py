"""Reconstruct six monthly closes from append-only synthetic billing histories."""

from argparse import ArgumentParser
from collections import defaultdict, namedtuple
import csv
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
import random
import sqlite3


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
RESTATED = "2025-09-01"
REGIONS = ("East", "West", "Central")
LINE = namedtuple("Line", "invoice_id service_day region units unit_cents billed paid "
                         "region_recorded quantity_recorded price_recorded")


def synthetic_ledger():
    rng = random.Random(15091)
    rows = {name: [] for name in ("customer", "contract", "region_history", "price_history",
                                   "invoice", "quantity_history", "receipt")}
    for number in range(36):
        customer = f"C{number:03d}"
        rows["customer"].append((customer,))
        region = REGIONS[number % len(REGIONS)]
        rows["region_history"].append((customer, "2025-01-01", "2025-07-01", "2024-12-02", region))
        if number % 7 == 0:
            rows["region_history"].append((customer, "2025-01-01", "2025-07-01", "2025-05-09",
                                          REGIONS[(number + 1) % len(REGIONS)]))
    for number in range(54):
        contract = f"K{number:03d}"
        rows["contract"].append((contract, f"C{number % 36:03d}"))
        base = rng.randint(1800, 7500)
        spring = base + rng.randint(50, 300)
        rows["price_history"].extend([
            (contract, "2025-01-01", "2025-04-01", "2024-12-14", base),
            (contract, "2025-04-01", "2025-07-01", "2025-03-20", spring)])
        if number % 4 == 0:
            rows["price_history"].append((contract, "2025-01-01", "2025-04-01",
                                         "2025-04-19", base - 85))
        if number % 5 == 0:
            rows["price_history"].append((contract, "2025-04-01", "2025-07-01",
                                         "2025-07-08", spring + 120))
        for month in range(1, 7):
            for day in (1, 17):
                service = date(2025, month, day)
                invoice = f"{contract}-{month:02d}-{day:02d}"
                units = rng.randint(15, 80)
                rows["invoice"].append((invoice, contract, service.isoformat()))
                rows["quantity_history"].append((invoice, (service + timedelta(days=1)).isoformat(),
                                                  units))
                if number == 0 and day == 1:
                    # Exactly on the first excluded day of the original close.
                    rows["quantity_history"].append((invoice, date(2025, month + 1, 5).isoformat(),
                                                      units + 2))
                elif rng.random() < 0.14:
                    revision = service + timedelta(days=45)
                    updated = units + rng.choice([-4, -2, 1, 3, 5])
                    rows["quantity_history"].append((invoice, revision.isoformat(), updated))
                initial_bill = units * (base if month < 4 else spring)
                # The deposit and balance have different effective and posting dates.
                deposit = initial_bill * 3 // 5
                effective = service + timedelta(days=9)
                delay = 38 if rng.random() < 0.12 else 1
                rows["receipt"].append((invoice + "-D", invoice, effective.isoformat(),
                                        (effective + timedelta(days=delay)).isoformat(), deposit))
                final_day = service + timedelta(days=37)
                rows["receipt"].append((invoice + "-B", invoice, final_day.isoformat(),
                                        final_day.isoformat(), initial_bill - deposit))
    return rows


def database(engine, rows):
    if engine == "duckdb":
        import duckdb
        conn = duckdb.connect(":memory:")
    else:
        conn = sqlite3.connect(":memory:")
        conn.execute("PRAGMA foreign_keys=ON")
    for ddl in (ROOT / "schema.sql").read_text(encoding="utf-8").split(";"):
        if ddl.strip():
            conn.execute(ddl)
    conn.execute("BEGIN TRANSACTION")
    for table, records in rows.items():
        markers = ", ".join(["?"] * len(records[0]))
        conn.executemany(f"INSERT INTO {table} VALUES ({markers})", records)
    conn.commit()
    return conn


def reference(rows, start, end, cutoff):
    """Independent Python reconstruction, indexed separately from the SQL windows."""
    customer_by_contract = dict(rows["contract"])
    prices, regions, units, payments = {}, {}, {}, defaultdict(int)
    for table, target in [("price_history", prices), ("region_history", regions)]:
        for entity, valid, until, recorded, value in sorted(rows[table], key=lambda row: row[3]):
            if recorded < cutoff:
                target[entity, valid, until] = recorded, value
    for invoice, recorded, quantity in sorted(rows["quantity_history"], key=lambda row: row[1]):
        if recorded < cutoff:
            units[invoice] = recorded, quantity
    for _, invoice, effective, recorded, cents in rows["receipt"]:
        if effective < end and recorded < cutoff:
            payments[invoice] += cents

    def effective_value(history, key, when):
        eligible = [value for (entity, begins, ends), value in history.items()
                    if entity == key and begins <= when < ends]
        if len(eligible) != 1:
            raise ValueError(f"Missing or overlapping schedule for {key} on {when}")
        return eligible[0]

    expected = {}
    for invoice, contract, day in rows["invoice"]:
        if start <= day < end:
            stamp_p, cents = effective_value(prices, contract, day)
            stamp_r, area = effective_value(regions, customer_by_contract[contract], day)
            stamp_u, quantity = units[invoice]
            expected[invoice] = LINE(invoice, day, area, quantity, cents, quantity * cents,
                                     payments[invoice], stamp_r, stamp_u, stamp_p)
    return expected


def snapshot(conn, rows, sql, start, end, cutoff):
    lines = [LINE(*item) for item in conn.execute(sql, (start, end, cutoff)).fetchall()]
    result = {row.invoice_id: row for row in lines}
    assert len(lines) == len(result) == 108
    assert result == reference(rows, start, end, cutoff)
    return result


def bridge(original, revised):
    """First move the original bill to its corrected region, then reprice the units."""
    by_region = {region: defaultdict(int) for region in REGIONS}
    details = []
    for invoice, old in original.items():
        new = revised[invoice]
        before, after = by_region[old.region], by_region[new.region]
        before["original"] += old.billed
        after["restated"] += new.billed
        before["cash_original"] += old.paid
        after["cash_restated"] += new.paid
        if new.region != old.region:
            before["transfer"] -= old.billed
            after["transfer"] += old.billed
        quantity = (new.units - old.units) * old.unit_cents
        price = (new.unit_cents - old.unit_cents) * new.units
        after["quantity"] += quantity
        after["price"] += price
        assert old.billed + quantity + price == new.billed
        if old != new:
            details.append([invoice, old.service_day, old.region, new.region,
                            old.units, new.units, old.unit_cents, new.unit_cents,
                            old.billed, quantity, price, new.billed, old.paid, new.paid,
                            new.region_recorded, new.quantity_recorded, new.price_recorded])
    assert sum(delta["transfer"] for delta in by_region.values()) == 0
    for delta in by_region.values():
        assert delta["original"] + delta["transfer"] + delta["quantity"] + delta["price"] == delta["restated"]
    return by_region, details


def run_reports(conn, rows):
    sql = (ROOT / "close.sql").read_text(encoding="utf-8")
    regional, monthly, revised_lines, snapshots = [], [], [], []
    keys = ["original", "transfer", "quantity", "price", "restated", "cash_original", "cash_restated"]
    for month in range(1, 7):
        start, end = date(2025, month, 1).isoformat(), date(2025, month + 1, 1).isoformat()
        close = date(2025, month + 1, 5).isoformat()
        original = snapshot(conn, rows, sql, start, end, close)
        updated = snapshot(conn, rows, sql, start, end, RESTATED)
        for label, invoices in (("original", original), ("restated", updated)):
            snapshots.extend((label, *line) for line in invoices.values())
        assert original.keys() == updated.keys()
        assert original == snapshot(conn, rows, sql, start, end, close)
        first = f"K000-{month:02d}-01"
        assert updated[first].units - original[first].units == 2
        assert updated[first].quantity_recorded == close
        region_totals, changes = bridge(original, updated)
        revised_lines.extend(changes)
        for region, amounts in region_totals.items():
            regional.append([start, region, *(amounts[k] for k in keys)])
        summary = [sum(values[k] for values in region_totals.values()) for k in keys]
        monthly.append([start, close, RESTATED, *summary, len(changes)])
    return {
        "invoice_snapshots.csv": (["vintage", *LINE._fields], snapshots),
        "monthly_close.csv": (["period", "close_exclusive", "restatement_exclusive", *keys,
                               "revised_invoices"], monthly),
        "region_bridge.csv": (["period", "region", *keys], regional),
        "invoice_changes.csv": (["invoice", "service_day", "old_region", "new_region", "old_units",
                                 "new_units", "old_unit_price", "new_unit_price", "original",
                                 "quantity_delta", "price_delta", "restated", "cash_original",
                                 "cash_restated", "region_version", "quantity_version",
                                 "price_version"], revised_lines),
    }


def dump(reports, verify):
    for filename, (columns, records) in reports.items():
        buf = StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(records)
        path = OUT / filename
        if verify:
            assert path.read_text(encoding="utf-8") == buf.getvalue(), filename
        else:
            path.write_text(buf.getvalue(), encoding="utf-8", newline="")


def draw(reports):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    navy, teal, muted, orange = "#112b46", "#007a70", "#53667b", "#bf5923"
    months = reports["monthly_close.csv"][1]
    regions = reports["region_bridge.csv"][1]
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.8))
    fig.subplots_adjust(top=0.695, bottom=0.28, left=0.085, right=0.965, wspace=0.38)
    fig.text(0.05, 0.91, "Billing operations  /  Synthetic ledger", weight="bold", color=teal,
             fontsize=12)
    fig.text(0.05, 0.803, "What changed after the original close?", weight="bold",
             color=navy, fontsize=22)
    positions = range(len(months))
    net = [(m[7] - m[3]) / 100 for m in months]
    ax.bar(positions, net, color=[teal if value > 0 else orange for value in net], width=0.62)
    ax.set_xticks(list(positions), ["Jan", "Feb", "Mar", "Apr", "May", "Jun"])
    ax.set_title("Net billing revision by month", loc="left", pad=12, fontsize=12,
                 color=navy, weight="bold")
    transfers = [sum(line[3] for line in regions if line[1] == name) / 100 for name in REGIONS]
    ax2.bar(range(3), transfers, width=0.53, color=[teal if value > 0 else orange for value in transfers])
    ax2.set_xticks(range(3), REGIONS)
    ax2.set_title("Regional transfers at original prices", pad=12, loc="left", fontsize=12,
                  color=navy, weight="bold")
    for axis in (ax, ax2):
        axis.set_axisbelow(True)
        axis.grid(axis="y", color="#d5e0e9")
        axis.yaxis.set_major_formatter(FuncFormatter(lambda n, _: f"${n/1000:,.1f}k"))
        axis.spines[:].set_visible(False)
        axis.tick_params(length=0, pad=7, colors=muted, labelsize=10)
        axis.axhline(0, color=navy, lw=1)
        axis.margins(y=0.15)
    fig.text(0.05, 0.135, f"{sum(m[-1] for m in months)} invoices changed"
             f"    |    Net billing change   ${sum(net):,.2f}"
             "    |    Regional transfers cancel across the full portfolio",
             color=navy, weight="bold", fontsize=11)
    fig.text(0.05, 0.067, "January to June 2025  /  Original close vs. information available"
             " through August 31, 2025  /  Illustrative USD", color=muted, fontsize=10)
    fig.savefig(OUT / "restatement.png", dpi=148, facecolor="white")
    plt.close(fig)


def main():
    parser = ArgumentParser()
    parser.add_argument("--engine", choices=("sqlite", "duckdb"), default="sqlite")
    parser.add_argument("--verify", action="store_true", help="Compare all reports to tracked CSVs")
    args = parser.parse_args()
    rows = synthetic_ledger()
    conn = database(args.engine, rows)
    try:
        reports = run_reports(conn, rows)
    finally:
        conn.close()
    OUT.mkdir(exist_ok=True)
    dump(reports, args.verify)
    if not args.verify:
        draw(reports)
    print("Engine", args.engine, "verified against line-level reference and regional bridges.")
    columns, records = reports["monthly_close.csv"]
    print({key: sum(row[i] for row in records) for i, key in enumerate(columns) if i >= 3})


if __name__ == "__main__":
    main()
