"""Rolling forecasts and lost-sales inventory simulation, using synthetic weekly demand."""
from pathlib import Path
import csv
from decimal import Decimal, ROUND_HALF_EVEN

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np

OUT = Path(__file__).resolve().parent / "results"
SEED = 913
WEEKS = 208
N = 60
LEAD = 2
HORIZON = LEAD + 1
CALIBRATION = range(104, 142)
WARMUP = 144
TEST = 156
GROUPS = np.repeat(["Steady", "Seasonal", "Intermittent"], 20)
METHODS = ("8-week mean", "Seasonal naive", "Croston SBA", "Seasonal blend")
ITEMS = np.arange(N)
POLICIES = ("Mean 90", "Selected 80", "Selected 90", "Selected 95")


def save(name, header, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as output:
        table = csv.writer(output, lineterminator="\n")
        table.writerow(header)
        table.writerows(rows)


def generate(seed=SEED):
    rng = np.random.default_rng(seed)
    unit_cost = rng.integers(7, 91, size=N)
    level = rng.uniform(14, 48, size=(1, N))
    t = np.arange(WEEKS)[:, None]
    phase = rng.uniform(0, 2 * np.pi, size=(1, N))
    season = 1 + .78 * np.sin(2 * np.pi * t / 52 + phase)
    demand = rng.poisson(level * (1 + t / 1100) * np.where(GROUPS == "Seasonal", season, 1))
    occurs = rng.random((WEEKS, 20)) < rng.uniform(.09, .35, size=20)
    demand[:, 40:] = occurs * (1 + rng.poisson(level[:, 40:] * .6, size=(WEEKS, 20)))
    return demand, unit_cost


def sba(history, smoothing=.15):
    """Croston's intermittent demand estimator with the Syntetos-Boylan adjustment."""
    size = np.zeros(N)
    gap = np.zeros(N)
    elapsed = np.zeros(N)
    for row in history:
        elapsed += 1
        active = row > 0
        alpha = np.where(gap == 0, 1, smoothing)
        size[active] += (alpha * (row - size))[active]
        gap[active] += (alpha * (elapsed - gap))[active]
        elapsed[active] = 0
    return (1 - smoothing / 2) * size / np.maximum(gap, 1)


def forecast(history):
    """Total demand over the lead time plus one review cycle, by method and SKU."""
    recent = history[-8:].mean(axis=0) * HORIZON
    seasonal = history[-52:-52 + HORIZON].sum(axis=0)
    previous = history[-104:-104 + HORIZON].sum(axis=0)
    # A bounded trend adjustment prevents extreme scaling for sparse series.
    trend = (history[-13:].sum(axis=0) + 1) / (history[-65:-52].sum(axis=0) + 1)
    blend = (.65 * seasonal + .35 * previous) * trend.clip(.8, 1.25)
    return np.array([recent, seasonal, sba(history) * HORIZON, blend])


def calibrate(demand):
    errors = []
    for origin in CALIBRATION:
        outcome = demand[origin:origin + HORIZON].sum(axis=0)
        errors.append(outcome - forecast(demand[:origin]))
    errors = np.array(errors)
    winner = np.abs(errors).mean(axis=0).argmin(axis=0)
    safety = {}
    for q in (.8, .9, .95):
        safety[q] = np.maximum(0, np.quantile(errors, q, axis=0, method="higher"))
    return winner, safety


def policies(chosen):
    """Use the same four replenishment rules on every synthetic path."""
    return zip(POLICIES, [np.zeros(N, int), chosen, chosen, chosen], [.9, .8, .9, .95], strict=True)


def simulate(demand, cost, predictions, model, buffer):
    """Receive, review the inventory position, order, then satisfy current demand."""
    on_hand = np.ceil(LEAD * demand[WARMUP - 13:WARMUP].mean(axis=0)).astype(int)
    shipments = np.zeros((WEEKS + LEAD, N), dtype=int)
    ledger = []
    for t in range(WARMUP, WEEKS):
        opening = on_hand.copy()
        on_hand += shipments[t]
        inbound = shipments[t + 1:t + LEAD].sum(axis=0)
        target = np.ceil(predictions[t][model, ITEMS] + buffer[model, ITEMS]).astype(int)
        placed = np.maximum(0, target - on_hand - inbound)
        shipments[t + LEAD] = placed
        served = np.minimum(on_hand, demand[t])
        lost = demand[t] - served
        on_hand -= served
        assert np.array_equal(opening + shipments[t] - served, on_hand)
        assert np.array_equal(lost + served, demand[t]) and on_hand.min() >= 0
        assert (on_hand + served + inbound + placed >= target).all()
        if t >= TEST:
            ledger.append([t, int(demand[t].sum()), int(served.sum()), int(lost.sum()),
                           int(on_hand @ cost), int(lost @ cost), int(placed.sum())])
    data = np.array(ledger)
    fill = 100 * data[:, 2].sum() / data[:, 1].sum()
    # Apply half-even cent rounding once per annual ledger, including half-cent ties.
    carrying = (Decimal(int(data[:, 4].sum())) * Decimal("0.005")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_EVEN
    )
    lost_margin = Decimal(int(data[:, 5].sum())) * Decimal("0.20")
    return [int(data[:, 3].sum()), round(fill, 3), round(data[:, 4].mean(), 2),
            float(carrying), float(lost_margin), float(carrying + lost_margin)], ledger


def score_forecasts(demand, predictions, chosen):
    origins = range(TEST, WEEKS - HORIZON + 1)
    outcomes = np.array([demand[t:t + HORIZON].sum(axis=0) for t in origins])
    estimates = np.array([predictions[t] for t in origins])
    rows = []
    for j, label in enumerate((*METHODS, "Selected by SKU")):
        values = estimates[:, j] if j < len(METHODS) else estimates[:, chosen, ITEMS]
        for group in ("All", "Steady", "Seasonal", "Intermittent"):
            mask = np.ones(N, dtype=bool) if group == "All" else GROUPS == group
            errors = values[:, mask] - outcomes[:, mask]
            total = outcomes[:, mask].sum()
            rows.append([label, group, round(100 * np.abs(errors).sum() / total, 3),
                         round(100 * errors.sum() / total, 3)])
    return rows


def plot(results, metrics):
    fig, (errors, trade) = plt.subplots(1, 2, figsize=(13, 5.8), gridspec_kw={"width_ratios": [1, 1.25]})
    fig.subplots_adjust(left=.135, right=.96, top=.73, bottom=.24, wspace=.38)
    fig.text(.035, .91, "Forecast accuracy and the price of availability", color="#112e43", size=20, weight="bold")
    fig.text(.036, .825, "60 synthetic SKUs   /   rolling three-week forecasts   /   one-year holdout", size=11, color="#465f71")
    scores = [row for row in metrics if row[1] == "All"]
    vals = [r[2] for r in scores]
    bars = errors.barh([r[0] for r in scores], vals, color=["#7c93a7"] * 4 + ["#087d70"], height=.58)
    errors.bar_label(bars, labels=[f"{v:.1f}%" for v in vals], padding=4, size=10)
    errors.set_xlim(0, max(vals) * 1.28)
    errors.invert_yaxis()
    errors.xaxis.set_major_formatter(PercentFormatter(100, decimals=0))
    errors.set_title("Weighted absolute error", weight="bold", loc="left", pad=12)
    trade.set_title("Annual holding and lost-margin cost", weight="bold", loc="left", pad=12)
    y = np.arange(len(results))
    hold = np.array([r[4] for r in results])
    loss = np.array([r[5] for r in results])
    trade.barh(y, hold / 1000, color="#103d60", height=.52, label="Holding")
    trade.barh(y, loss / 1000, left=hold / 1000, color="#d48b4a", height=.52, label="Lost margin")
    trade.set_yticks(y, POLICIES)
    trade.invert_yaxis()
    for i, row in enumerate(results):
        trade.text(row[-1] / 1000 + .35, i, f"{row[2]:.1f}% fill", va="center", size=9)
    trade.set_xlim(0, (hold + loss).max() / 1000 * 1.4)
    trade.set_xlabel("USD, thousands", labelpad=9)
    trade.legend(loc="upper left", bbox_to_anchor=(-.02, -.20), ncol=2, frameon=False)
    for ax in (trade, errors):
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#e1eaf0")
        ax.tick_params(length=0, labelcolor="#354f62")
        ax.spines[:].set_visible(False)
    fig.text(.135, .08, "80, 90 and 95 indicate buffer percentiles.", color="#465f71", size=10)
    fig.savefig(OUT / "policy.png", dpi=150)
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    demand, cost = generate()
    assert max(CALIBRATION) + HORIZON <= WARMUP < TEST
    chosen, safety = calibrate(demand)
    predictions = {t: forecast(demand[:t]) for t in range(WARMUP, WEEKS)}
    # A future shock must leave calibration and the first test forecast unchanged.
    adversarial = demand.copy()
    adversarial[TEST:] = 10_000
    check_models, check_safety = calibrate(adversarial)
    assert np.array_equal(chosen, check_models)
    assert all(np.array_equal(safety[q], check_safety[q]) for q in safety)
    assert np.array_equal(predictions[TEST], forecast(adversarial[:TEST]))
    metrics = score_forecasts(demand, predictions, chosen)
    results, weekly = [], []
    for name, model, q in policies(chosen):
        summary, ledger = simulate(demand, cost, predictions, model, safety[q])
        results.append([name, *summary])
        weekly.extend([[name, *record] for record in ledger])
    save("policy.csv", ["policy", "unfilled_units", "fill_pct", "average_stock_usd", "holding_usd",
                        "margin_lost_usd", "total_penalty_usd"], results)
    save("forecast.csv", ["method", "segment", "wape_pct", "bias_pct"], metrics)
    save("weekly.csv", ["policy", "week", "demand", "served", "unfilled", "closing_stock_usd",
                        "unfilled_at_cost_usd", "ordered"], weekly)
    save("selection.csv", ["sku", "segment", "unit_cost_usd", "method", "buffer90_units"],
         ((f"S{i:03}", GROUPS[i], cost[i], METHODS[chosen[i]], round(safety[.9][chosen[i], i], 4)) for i in ITEMS))
    save("demand.csv", ["week", *[f"S{i:03}" for i in ITEMS]], ([t, *row] for t, row in enumerate(demand)))
    plot(results, metrics)
    for row in results:
        print(", ".join(map(str, row)))


if __name__ == "__main__":
    main()
