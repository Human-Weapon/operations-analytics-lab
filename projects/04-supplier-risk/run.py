"""Exhaustive sourcing under correlated disruption. All inputs are fictional."""
from pathlib import Path
import csv
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
DEMAND_LOTS = 40
LOT = 100
TAIL = .10
RESCUE_LIMIT = 650
RESCUE_COST = 49
UNFILLED_COST = 116
RISK_WEIGHT = .35
# Code, cost per accepted unit, fixed order fee, minimum lots, maximum lots.
VENDORS = [
    ("A", 23, 240, 4, 24),
    ("B", 24, 300, 6, 21),
    ("C", 26, 270, 4, 17),
    ("D", 27, 190, 4, 16),
    ("E", 29, 350, 5, 15),
]
# Scenario, probability, units delivered on time and accepted per 100 ordered.
STATES = [
    ("Normal", .65, 98, 98, 99, 99, 99),
    ("A offline", .06, 0, 98, 99, 99, 99),
    ("B delayed", .08, 98, 40, 99, 99, 99),
    ("C and E blocked", .06, 98, 98, 10, 99, 35),
    ("A and B delayed", .09, 45, 50, 99, 99, 99),
    ("D quality hold", .06, 98, 98, 99, 18, 99),
]
PROBS = np.array([row[1] for row in STATES])
RATES = np.array([row[2:] for row in STATES])
PRICES = np.array([row[1] for row in VENDORS])
FEES = np.array([row[2] for row in VENDORS])
CODES = [v[0] for v in VENDORS]


def save(name, header, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def feasible_orders(index=0, remaining=DEMAND_LOTS):
    """Enumerate integer commitments once, pruning impossible residual demand."""
    if index == len(VENDORS):
        if remaining == 0:
            yield ()
        return
    _, _, _, minimum, capacity = VENDORS[index]
    later_capacity = sum(v[4] for v in VENDORS[index + 1:])
    for lots in (0, *range(minimum, min(capacity, remaining) + 1)):
        if remaining - lots <= later_capacity:
            for tail in feasible_orders(index + 1, remaining - lots):
                yield (lots, *tail)


def evaluate(orders, rescue_limit):
    delivered = orders @ RATES.T
    remaining = DEMAND_LOTS * LOT - delivered
    rescue = np.minimum(remaining, rescue_limit)
    missed = remaining - rescue
    purchases = orders @ (RATES * PRICES).T
    setup = (orders > 0) @ FEES
    costs = purchases + setup[:, None] + RESCUE_COST * rescue + UNFILLED_COST * missed
    assert (delivered + rescue + missed == DEMAND_LOTS * LOT).all()
    assert missed.min() >= 0
    return costs, delivered, rescue, missed


def tail_mean(costs, weights):
    """Mean over exactly the worst TAIL mass, splitting boundary scenarios."""
    ranking = np.argsort(-costs, axis=1)
    mass = weights[ranking]
    before = np.cumsum(mass, axis=1) - mass
    selected = np.minimum(mass, np.maximum(TAIL - before, 0))
    assert np.allclose(selected.sum(axis=1), TAIL)
    return (np.take_along_axis(costs, ranking, axis=1) * selected).sum(axis=1) / TAIL


def verify_one(order, costs, cvar):
    """Independent scalar revaluation and variational definition of discrete CVaR."""
    for state, cost in zip(STATES, costs, strict=True):
        units = sum(n * u for n, u in zip(order, state[2:]))
        short = DEMAND_LOTS * LOT - units
        spot = min(RESCUE_LIMIT, short)
        bill = sum(n * u * v[1] + v[2] for n, u, v in zip(order, state[2:], VENDORS) if n)
        assert bill + spot * RESCUE_COST + (short - spot) * UNFILLED_COST == cost
    direct = min(x + np.maximum(0, costs - x) @ PROBS / TAIL for x in costs)
    assert math.isclose(cvar, direct, abs_tol=1e-7)


def plot(orders, indices, names, expected, cvar):
    fig, (left, right) = plt.subplots(1, 2, figsize=(12.8, 5.4), gridspec_kw={"width_ratios": [1.2, 1]})
    fig.subplots_adjust(left=.145, right=.955, top=.74, bottom=.24, wspace=.28)
    fig.text(.025, .92, "A backup source changes the cost of disruption", size=20, weight="bold", color="#112e43")
    fig.text(.025, .84, "4,000 units  /  one purchase cycle  /  six synthetic supply scenarios", size=11, color="#465f71")
    y = np.arange(len(names))
    offset = np.zeros(len(names))
    colors = ["#163b58", "#21678b", "#0f8174", "#bf7146", "#6b5688"]
    for code, width, color in zip(CODES, orders[indices].T, colors):
        left.barh(y, width, left=offset, color=color, height=.52, label=code, edgecolor="white")
        for row, qty in enumerate(width):
            if qty:
                left.text(offset[row] + qty / 2, row, f"{code} {qty}", ha="center", va="center", color="white", fontsize=9, weight="bold")
        offset += width
    left.set_yticks(y, names)
    left.set_xlim(0, 40)
    left.set_xticks([0, 10, 20, 30, 40])
    left.set_title("Committed lots by supplier", loc="left", weight="bold", pad=12)
    for row, i in enumerate(indices):
        right.plot([expected[i], cvar[i]], [row, row], color="#b3c7d0", lw=4)
        for v, col in [(expected[i], "#0f8174"), (cvar[i], "#a04725")]:
            right.scatter(v, row, color=col, s=80, zorder=3)
            offset_x = -6 if v == expected[i] else 6
            right.annotate(f"${v / 1000:.1f}k", (v, row), xytext=(offset_x, 11),
                           textcoords="offset points", ha="center", color=col, weight="bold", size=10)
    right.set_title("Expected cost vs. worst 10% mean", loc="left", weight="bold", pad=12)
    right.set_yticks([])
    right.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"${x / 1000:.0f}k"))
    right.margins(x=.16)
    for ax in (left, right):
        ax.set_ylim(len(names) - .48, -.65)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, labelcolor="#354f62")
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#e4ebf0")
    fig.text(.145, .10, "One lot = 100 units", color="#465f71", size=10)
    fig.text(.59, .10, "● Expected cost", color="#0f8174", size=10, weight="bold")
    fig.text(.755, .10, "● Tail cost (CVaR)", color="#a04725", size=10, weight="bold")
    fig.savefig(OUT / "allocation.png", dpi=150)
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    assert np.isclose(PROBS.sum(), 1) and (PROBS > 0).all()
    orders = np.array(list(feasible_orders()))
    assert (orders.sum(axis=1) == DEMAND_LOTS).all()
    for qty, vendor in zip(orders.T, VENDORS):
        assert ((qty == 0) | ((qty >= vendor[3]) & (qty <= vendor[4]))).all()
    costs, delivered, rescue, missed = evaluate(orders, RESCUE_LIMIT)
    expected = costs @ PROBS
    cvar = tail_mean(costs, PROBS)
    score = expected + RISK_WEIGHT * (cvar - expected)
    # A then B fill the 40-lot commitment at their quoted rates.
    baseline = np.flatnonzero((orders == [24, 16, 0, 0, 0]).all(axis=1)).item()
    selected = [baseline, int(expected.argmin()), int(score.argmin())]
    names = ["Price first", "Expected cost", "Risk adjusted"]
    save("vendors.csv", ["supplier", "price_usd", "order_fee_usd", "minimum_lots", "capacity_lots"], VENDORS)
    save("scenarios.csv", ["scenario", "probability", *[f"accepted_per_lot_{c}" for c in CODES]], STATES)
    rows, detail = [], []
    for name, i in zip(names, selected):
        verify_one(orders[i], costs[i], cvar[i])
        rows.append([name, *orders[i], round(expected[i], 2), round(cvar[i], 2),
                     round(missed[i] @ PROBS, 2), int(missed[i].max())])
        for j, state in enumerate(STATES):
            detail.append([name, state[0], delivered[i, j], rescue[i, j], missed[i, j], costs[i, j]])
    save("policies.csv", ["policy", *CODES, "expected_usd", "cvar90_usd", "expected_unfilled", "max_unfilled"], rows)
    save("outcomes.csv", ["policy", "state", "accepted", "rescue", "unfilled", "total_usd"], detail)
    stress = []
    for capacity in (0, 350, 650, 950):
        alternative = evaluate(orders, capacity)[0]
        mean = alternative @ PROBS
        tail = tail_mean(alternative, PROBS)
        for weight in (0, .15, RISK_WEIGHT, .65, 1):
            combined = mean + weight * (tail - mean)
            i = int(combined.argmin())
            stress.append([capacity, weight, *orders[i], round(mean[i], 2), round(tail[i], 2),
                           round(combined[selected[2]] - combined[i], 2)])
    save("sensitivity.csv", ["rescue_capacity", "risk_weight", *CODES, "expected_usd",
                             "cvar90_usd", "base_policy_regret_usd"], stress)
    plot(orders, selected, names, expected, cvar)
    print(f"Evaluated {len(orders):,} feasible orders. Unit and independent cost audits passed.")
    for row in rows:
        print(", ".join(map(str, row)))


if __name__ == "__main__":
    main()
