"""Trace every invoice to both its receipt gate and its approval gate."""
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent / "results"
OUT.mkdir(exist_ok=True)


def event_log():
    rng = random.Random(2225)
    events, planted = [], {}
    for po in range(1, 751):
        start = datetime(2025, 1, 1) + timedelta(hours=rng.randrange(2000))
        quantity = rng.randint(70, 140)
        split = rng.randint(20, quantity - 20)
        lag = rng.random() < 0.24
        final_hour = rng.randrange(260, 350) if lag else rng.randrange(55, 135)
        for hour, action, units in [(0, "Created", quantity), (48, "Received", split),
                                    (final_hour, "Received", quantity - split)]:
            events.append((po, "", action, start + timedelta(hours=hour), units))
        invoice_qty = [quantity] if rng.random() < 0.4 else [split, quantity - split]
        for idx, units in enumerate(invoice_qty):
            invoice = f"{po}-{idx}"
            arrival = rng.randrange(16, 35) + 25 * idx
            rework = rng.random() < 0.16
            approvals = [arrival + rng.randrange(4, 28)]
            if rework:
                approvals.append(approvals[-1] + rng.randrange(115, 205))
            # A scheduled payment run follows clearance by 4 to 20 hours.
            gate = final_hour if idx == len(invoice_qty) - 1 else 48
            cleared = max(approvals[-1], gate)
            paid = cleared + rng.randrange(4, 21)
            planted[invoice] = (rework, gate, cleared, units)
            events.append((po, invoice, "Invoice", start + timedelta(hours=arrival), units))
            for hour in approvals:
                events.append((po, invoice, "Approved", start + timedelta(hours=hour), 0))
            events.append((po, invoice, "Paid", start + timedelta(hours=paid), units))
    return pd.DataFrame(events, columns=["order_id", "invoice", "action", "time", "units"]), planted


def reconstruct(events):
    for order, log in events.groupby("order_id"):
        start = log.loc[log.action == "Created", "time"].item()
        receipts = log[log.action == "Received"].sort_values("time")
        cumulative = receipts.units.cumsum()
        invoices = log[log.action == "Invoice"].sort_values("time")
        assert cumulative.iloc[-1] == invoices.units.sum() == log.loc[log.action == "Created", "units"].item()
        claimed = 0
        for invoice in invoices.itertuples():
            claimed += invoice.units
            enough = receipts.loc[cumulative >= claimed, "time"].iloc[0]
            detail = log[log.invoice == invoice.invoice]
            approvals = detail.loc[detail.action == "Approved", "time"].sort_values()
            payment = detail.loc[detail.action == "Paid", "time"].item()
            released = max(approvals.iloc[-1], enough)
            assert payment >= released and approvals.iloc[0] >= invoice.time
            assert detail.loc[detail.action == "Paid", "units"].item() == invoice.units
            receipt_wait = max(0, (enough - approvals.iloc[-1]).total_seconds() / 3600)
            reapproval_wait = (released - max(enough, approvals.iloc[0])).total_seconds() / 3600
            yield dict(order_id=order, invoice=invoice.invoice, units=invoice.units,
                       receipt_hour=(enough - start).total_seconds() / 3600,
                       release_hour=(released - start).total_seconds() / 3600,
                       hours_to_pay=(payment - invoice.time).total_seconds() / 3600,
                       receipt_wait=receipt_wait, reapproval_wait=reapproval_wait,
                       reworked=int(len(approvals) > 1), split=int(len(invoices) > 1))


def main():
    events, answer_key = event_log()
    shuffled = events.sample(frac=1, random_state=905)
    traces = pd.DataFrame(reconstruct(shuffled))
    assert traces.invoice.is_unique and len(traces) == len(answer_key)
    for row in traces.itertuples():
        assert answer_key[row.invoice] == (bool(row.reworked), row.receipt_hour, row.release_hour, row.units)
    assert (traces.receipt_wait + traces.reapproval_wait <= traces.hours_to_pay).all()
    events[events.order_id <= 20].to_csv(OUT / "events_example.csv", index=False)
    traces.to_csv(OUT / "invoice_paths.csv", index=False)
    variants = traces.groupby(["split", "reworked"]).agg(
        invoices=("invoice", "size"), median_hours=("hours_to_pay", "median"),
        p90_hours=("hours_to_pay", lambda x: x.quantile(0.90)),
        receipt_delay=("receipt_wait", "sum"), reapproval_delay=("reapproval_wait", "sum"))
    variants.to_csv(OUT / "variants.csv", float_format="%.2f")
    print(len(events), len(traces))
    print(variants.to_string())
    print(traces[["receipt_wait", "reapproval_wait"]].sum())


if __name__ == "__main__":
    main()
