"""Compare four fixed inventory policies on fresh simulated paths, paired by seed."""
import csv
from decimal import Decimal
import numpy as np

import run

SEEDS = range(21000, 21020)
CAP_USD = 70_000
DRAWS = 5_000


def verify_ledger(ledger, demand, summary):
    """Rebuild cost and service using integer mills and the published weekly ledger."""
    assert [row[0] for row in ledger] == list(range(run.TEST, run.WEEKS))
    units = sum(row[1] for row in ledger)
    missed = sum(row[3] for row in ledger)
    assert units == int(demand[run.TEST:].sum())
    assert units - missed == sum(row[2] for row in ledger)
    assert missed == summary[0] and abs(100 * (1 - missed / units) - summary[1]) <= .000501
    stock_value = sum(row[4] for row in ledger)
    assert abs(stock_value / len(ledger) - summary[2]) <= .005001
    mills = 5 * stock_value + 200 * sum(row[5] for row in ledger)
    assert round(Decimal(mills) / 1000, 2) == Decimal(str(summary[-1]))


def evaluate(seed):
    demand, prices = run.generate(seed)
    # Prevent access to the warm-up or test demand in model choice and quantile fitting.
    model, safety = run.calibrate(demand[:run.WARMUP])
    predictions = {week: run.forecast(demand[:week]) for week in range(run.WARMUP, run.WEEKS)}
    scores = run.score_forecasts(demand, predictions, model)
    wape = {r[0]: r[2] for r in scores if r[1] == "All"}
    rows = []
    for name, methods, q in run.policies(model):
        summary, ledger = run.simulate(demand, prices, predictions, methods, safety[q])
        verify_ledger(ledger, demand, summary)
        error = wape[run.METHODS[0]] if name == run.POLICIES[0] else wape["Selected by SKU"]
        rows.append([seed, name, error, *summary])
    return rows


def aggregate(paths):
    """Resample whole matching worlds. A positive saving favors the candidate."""
    rng = np.random.default_rng(571)
    indexes = rng.integers(0, len(paths), size=(DRAWS, len(paths)))
    # Keep costs in integer cents for paired comparisons, rounding only at export.
    cents = np.rint(paths[:, :, -1] * 100).astype(np.int64)
    stock = paths[:, :, 4]
    result = []
    for i, name in enumerate(run.POLICIES):
        delta_cents = cents[:, 0] - cents[:, i]
        lower, upper = np.quantile(delta_cents[indexes].mean(axis=1) / 100, [.025, .975])
        wins = np.count_nonzero(cents[:, i] == cents.min(axis=1))
        cost_mean = Decimal(int(cents[:, i].sum())) / (100 * len(paths))
        paired_savings = Decimal(int(delta_cents.sum())) / (100 * len(paths))
        result.append([
            name, len(paths), round(paths[:, i, 1].mean(), 3),
            round(paths[:, i, 3].mean(), 3), round(stock[:, i].mean(), 2),
            round(cost_mean, 2), round(paired_savings, 2),
            round(lower, 2), round(upper, 2), wins,
            np.count_nonzero(stock[:, i] <= CAP_USD),
        ])
    return result


def main():
    run.OUT.mkdir(exist_ok=True)
    assert run.SEED not in SEEDS
    assert max(run.CALIBRATION) + run.HORIZON <= run.WARMUP < run.TEST
    worlds = [evaluate(seed) for seed in SEEDS]
    assert all(tuple(row[1] for row in world) == run.POLICIES for world in worlds)
    # Exclude the text policy name. Positions are seed, WAPE, missed, fill, stock and costs.
    paths = np.array([[[r[0], *r[2:]] for r in world] for world in worlds], dtype=float)
    assert np.isfinite(paths).all()
    assert (paths[:, :, 0] == np.array(SEEDS)[:, None]).all()
    assert np.allclose(paths[:, :, -3] + paths[:, :, -2], paths[:, :, -1])
    result = aggregate(paths)
    run.save("fresh_paths.csv", [
        "seed", "policy", "wape_pct", "unfilled_units", "fill_pct", "average_stock_usd",
        "holding_usd", "margin_lost_usd", "total_penalty_usd",
    ], (row for world in worlds for row in world))
    run.save("fresh_summary.csv", [
        "policy", "paths", "mean_wape_pct", "mean_fill_pct", "mean_stock_usd", "mean_penalty_usd",
        "mean_savings_vs_mean90_usd", "paired_ci025_usd", "paired_ci975_usd",
        "lowest_cost_paths", "paths_at_or_under_70000_usd",
    ], result)
    with (run.OUT / "fresh_paths.csv").open(encoding="utf-8", newline="") as handle:
        saved = list(csv.DictReader(handle))
    assert len({(r["seed"], r["policy"]) for r in saved}) == len(SEEDS) * len(run.POLICIES)
    for row in result:
        print(", ".join(map(str, row)))


if __name__ == "__main__":
    main()
