"""Reconcile two simulated quarters without a rounding plug."""
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "results"
OUT.mkdir(exist_ok=True)
FACETS = ["Volume", "Mix", "Price", "Cost", "Returns"]


def sales():
    rng = np.random.default_rng(9103)
    n = 120
    category = np.repeat(["Repair", "Hardware", "Safety", "Consumables"], n // 4)
    unit_cost = rng.integers(175, 5200, n)
    price = np.rint(unit_cost * np.repeat([1.85, 1.44, 1.32, 1.18], n // 4)).astype(int)
    quantity = rng.integers(700, 2100, n)
    next_qty = np.rint(quantity * rng.uniform(0.95, 1.05, n)
                       * np.repeat([0.83, 1.06, 1.15, 1.57], n // 4)).astype(int)
    price_change = rng.uniform(-0.018, 0.06, n)
    inflation = rng.uniform(0.02, 0.092, n)
    rows = []
    for period, units, prices, costs, rate in (
        ("Q1", quantity, price, unit_cost, 0.022),
        ("Q2", next_qty, np.rint(price * (1 + price_change)).astype(int),
         np.rint(unit_cost * (1 + inflation)).astype(int), 0.043),
    ):
        returns = rng.binomial(units, rate)
        rows.append(pd.DataFrame(dict(period=period, family=category,
            sku=[f"P{i+1:03}" for i in range(n)], units=units, price_cents=prices,
            cost_cents=costs, returned=returns)))
    return pd.concat(rows, ignore_index=True)


def bridge(df):
    # Returns receive a full refund. Stock is recovered at cost, with a $4 handling charge.
    df = df.copy()
    df["unit_margin"] = df.price_cents - df.cost_cents
    df["refund_loss"] = df.returned * (df.unit_margin + 400)
    df["net_sales"] = (df.units - df.returned) * df.price_cents
    df["profit"] = df.net_sales - (df.units - df.returned) * df.cost_cents - 400 * df.returned
    q1, q2 = [df[df.period == quarter].set_index("sku").sort_index() for quarter in ("Q1", "Q2")]
    assert q1.index.is_unique and q1.index.equals(q2.index)
    expected = q1.units * (q2.units.sum() / q1.units.sum())
    result = pd.DataFrame({
        "family": q1.family, "Q1": q1.profit, "Q2": q2.profit,
        "Volume": (expected - q1.units) * q1.unit_margin,
        "Mix": (q2.units - expected) * q1.unit_margin,
        "Price": q2.units * (q2.price_cents - q1.price_cents),
        "Cost": -q2.units * (q2.cost_cents - q1.cost_cents),
        "Returns": q1.refund_loss - q2.refund_loss,
    })
    result["Change"] = result.Q2 - result.Q1
    assert np.allclose(result[FACETS].sum(axis=1), result.Change, rtol=0, atol=1e-7)
    return result, df.groupby("period")[["net_sales", "profit"]].sum()


def main():
    data = sales()
    delta, totals = bridge(data)
    identical = data[data.period == "Q1"]
    same, _ = bridge(pd.concat([identical, identical.assign(period="Q2")]))
    assert np.max(abs(same[FACETS].values)) < 1e-7
    data.to_csv(OUT / "sales.csv", index=False)
    # Allocate fractional cents to Mix as the exact complement of rounded Volume.
    exact_pair = (delta.Volume + delta.Mix).round().astype(int)
    delta.Volume = delta.Volume.round().astype(int)
    delta.Mix = exact_pair - delta.Volume
    assert (delta[FACETS].sum(axis=1) == delta.Change).all()
    delta.sort_values("Change").to_csv(OUT / "bridge_cents.csv")
    totals.to_csv(OUT / "pnl_cents.csv")
    print(totals / 100)
    print(delta.groupby("family")[FACETS + ["Change"]].sum() / 100)
    print(delta[FACETS].sum() / 100)


if __name__ == "__main__":
    main()
