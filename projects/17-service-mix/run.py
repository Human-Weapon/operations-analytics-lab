"""Separate on-time performance from changes in the dispatch mix."""

import csv
from datetime import date, timedelta
from fractions import Fraction
from itertools import product
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


OUT = Path(__file__).resolve().parent / "results"
SITES = ("Alder", "Birch", "Cedar", "Maple")
ROUTES = ("Urban", "Regional", "Remote")
CELLS = list(product(SITES, ROUTES))
COUNTS = "dispatches_p1 on_time_p1 dispatches_p2 on_time_p2"
WEEKS = 52
STARTS = (date(2024, 1, 1), date(2024, 12, 30))
DRAWS = 5000
BOOT_SEED = 17052
METRICS = ("observed_p1_pct", "observed_p2_pct", "standardized_p2_pct",
           "observed_change_pp", "within_change_pp", "mix_change_pp")


def write_csv(name, header, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header.split())
        writer.writerows(rows)


def generate():
    """Make matched week pairs with common shocks to volume and punctuality."""
    rng = np.random.default_rng(17051)
    volume = np.array([[620, 480, 525, 590], [685, 650, 580, 710]])
    mix = np.array([
        [[.64, .24, .12], [.60, .30, .10], [.70, .20, .10], [.58, .26, .16]],
        [[.39, .32, .29], [.31, .28, .41], [.44, .26, .30], [.33, .30, .37]],
    ])
    assert np.allclose(mix.sum(axis=-1), 1)
    target = np.array([[.960, .890, .715], [.975, .917, .760]])
    base_log_odds = np.log(target / (1 - target))[:, None, :]
    site_effect = np.array([.08, -.11, .13, -.04])[:, None]
    for week in range(WEEKS):
        # Both years share the difficulty of this trading week. The periods
        # also have independent operational noise and changes in route demand.
        load = rng.normal()
        log_demand = (.10 * load + rng.normal(0, .09, (1, 1, 3))
                      + rng.normal(0, .08, (2, 4, 3)))
        n = rng.poisson(volume[:, :, None] * mix * np.exp(log_demand))
        log_odds = (base_log_odds + site_effect - .13 * load + rng.normal(0, .12)
                    + rng.normal(0, .08, (2, 1, 1)) + rng.normal(0, .08, n.shape))
        y = rng.binomial(n, 1 / (1 + np.exp(-log_odds)))
        for i, site in enumerate(SITES):
            for j, route in enumerate(ROUTES):
                yield week, site, route, n[0, i, j], y[0, i, j], n[1, i, j], y[1, i, j]


def validate(records, starts=STARTS):
    """Require a complete, non-overlapping panel with common support."""
    if starts[0] + timedelta(weeks=WEEKS) > starts[1]:
        raise ValueError("Overlapping periods")
    if any(start.weekday() for start in starts):
        raise ValueError("Weeks must start on Monday")
    index = {pair: i for i, pair in enumerate(CELLS)}
    data = np.zeros((WEEKS, len(CELLS), 4), dtype=np.int64)
    seen = set()
    for week, site, route, n1, y1, n2, y2 in records:
        if type(week) is not int or (site, route) not in index or week not in range(WEEKS):
            raise ValueError("Unknown cell or week")
        key = week, index[site, route]
        if key in seen:
            raise ValueError("Duplicate week and cell")
        seen.add(key)
        counts = n1, y1, n2, y2
        if any(isinstance(x, bool) or not isinstance(x, (int, np.integer)) for x in counts):
            raise ValueError("Counts must be integers")
        if n1 <= 0 or n2 <= 0:
            raise ValueError("No common support")
        if not (0 <= y1 <= n1 and 0 <= y2 <= n2):
            raise ValueError("Invalid on-time count")
        data[key] = counts
    if len(seen) != WEEKS * len(CELLS):
        raise ValueError("Incomplete panel")
    return data


def metrics(cells):
    """One row or draw contains several cells and four integer counts per cell."""
    n1, y1, n2, y2 = np.moveaxis(cells, -1, 0)
    if np.any(n1 <= 0) or np.any(n2 <= 0) or n1.size == 0:
        raise ValueError("No common support")
    total1, total2 = n1.sum(axis=-1), n2.sum(axis=-1)
    r1 = y1.sum(axis=-1) / total1
    r2 = y2.sum(axis=-1) / total2
    fixed = (n1 * (y2 / n2)).sum(axis=-1) / total1
    return 100 * np.stack((r1, r2, fixed, r2 - r1, fixed - r1, r2 - fixed), axis=-1)


def contributions(totals):
    """Check the network decomposition with rational arithmetic before rounding."""
    n1, y1, n2, y2 = map(int, totals.sum(axis=0))
    within_sum = mix_sum = Fraction(0)
    rows = []
    for (site, route), counts in zip(CELLS, totals, strict=True):
        a, b, c, d = map(int, counts)
        w1, w2 = Fraction(a, n1), Fraction(c, n2)
        p1, p2 = Fraction(b, a), Fraction(d, c)
        within = w1 * (p2 - p1)
        mix = (w2 - w1) * p2
        assert within + mix == Fraction(d, n2) - Fraction(b, n1)
        within_sum += within
        mix_sum += mix
        rows.append((site, route, *(float(x * 100) for x in (w1, w2, p1, p2, within, mix))))
    change = Fraction(y2, n2) - Fraction(y1, n1)
    assert within_sum + mix_sum == change
    np.testing.assert_allclose(metrics(totals)[3:], [float(x * 100) for x in
                                                    (change, within_sum, mix_sum)], atol=1e-12)
    return rows


def summarize(data):
    totals = data.sum(axis=0)
    write_csv("service_mix.csv", "site route " + COUNTS,
              ((*cell, *row) for cell, row in zip(CELLS, totals, strict=True)))
    write_csv("cell_effects.csv", "site route weight_p1_pct weight_p2_pct rate_p1_pct rate_p2_pct "
              "within_contribution_pp mix_contribution_pp", contributions(totals))
    write_csv("weekly.csv", "week_pair week_start_p1 week_start_p2 site route " + COUNTS,
              ((week + 1, *(start + timedelta(weeks=week) for start in STARTS), *cell, *data[week, i])
               for week in range(WEEKS) for i, cell in enumerate(CELLS)))
    # One set of paired week multiplicities per draw preserves cross-site dependence.
    rng = np.random.default_rng(BOOT_SEED)
    weights = rng.multinomial(WEEKS, np.full(WEEKS, 1 / WEEKS), size=DRAWS)
    draws = (weights @ data.reshape(WEEKS, -1)).reshape(DRAWS, len(CELLS), 4)
    subsets = [("network", "All", list(range(len(CELLS))))]
    for dim, field, values in [(0, "site", SITES), (1, "route", ROUTES)]:
        for label in values:
            subsets.append((field, label, [i for i, key in enumerate(CELLS) if key[dim] == label]))
    summary, intervals, results = [], [], {}
    for field, label, idx in subsets:
        point = metrics(totals[idx])
        boot = metrics(draws[:, idx])
        np.testing.assert_allclose(boot[:, 3], boot[:, 4] + boot[:, 5], atol=1e-12)
        lo, hi = np.quantile(boot, [.025, .975], axis=0)
        counts = totals[idx].sum(axis=0)
        results[label] = counts, point
        summary.append((field, label, *counts, *point))
        intervals.extend((field, label, name, DRAWS, p, low, high)
                         for name, p, low, high in zip(METRICS, point, lo, hi, strict=True))
    write_csv("summary.csv", "level group " + COUNTS + " " + " ".join(METRICS), summary)
    write_csv("intervals.csv", "level group metric draws estimate low_95 high_95", intervals)
    return results


def expect_failure(message, function, *args):
    try:
        function(*args)
    except ValueError as exc:
        assert str(exc) == message, exc
    else:
        raise AssertionError(f"Expected rejection: {message}")


def test_cases(records, data):
    expect_failure("Overlapping periods", validate, records, (STARTS[0], STARTS[1] - timedelta(days=1)))
    expect_failure("Incomplete panel", validate, records[1:])
    expect_failure("Duplicate week and cell", validate, records + records[:1])
    expect_failure("Unknown cell or week", validate, [(0, "Unknown", "Urban", 1, 0, 1, 1)])
    for counts, reason in [
        ((3.5, 1, 2, 1), "Counts must be integers"),
        ((2, True, 2, 1), "Counts must be integers"),
        ((2, -1, 2, 1), "Invalid on-time count"),
        ((2, 1, 2, 3), "Invalid on-time count"),
        ((0, 0, 2, 1), "No common support"),
        ((2, 1, 0, 0), "No common support"),
    ]:
        expect_failure(reason, validate, [(*records[0][:3], *counts)])
    # Both aggregate denominators are positive, yet the periods share no cell.
    expect_failure("No common support", metrics, np.array([[10, 8, 0, 0], [0, 0, 10, 9]]))
    # Fixed mix and all-late to all-on-time boundaries.
    np.testing.assert_allclose(metrics(np.array([[10, 0, 20, 20]])),
                               [0, 100, 100, 100, 100, 0])
    # Only weights change, from 90/10 to 10/90. Cell rates stay at 100% and 0%.
    np.testing.assert_allclose(metrics(np.array([[9, 9, 1, 1], [1, 0, 9, 0]])),
                               [90, 10, 90, -80, 0, -80])
    # With a fixed schedule of simulated counts, all twelve rates must improve.
    totals = data.sum(axis=0)
    n1, y1, n2, y2 = totals.T
    assert np.all(y2 * n1 > y1 * n2)
    assert metrics(totals)[3] < 0
    assert np.all(metrics(totals.reshape(len(SITES), len(ROUTES), 4).transpose(1, 0, 2))[:, 3] > 0)
    unchanged = np.tile(totals[:, :2], (1, 2))
    np.testing.assert_allclose(metrics(unchanged)[3:], 0, atol=1e-12)


def draw(results):
    ink, teal, blue, rust, muted = "#152D42", "#04786C", "#366F9F", "#B64832", "#536679"
    counts, (r1, r2, fixed, observed, within, mix) = results["All"]
    shares = np.array([results[route][0][::2] / counts[::2] for route in ROUTES]) * 100
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink})
    fig = plt.figure(figsize=(13.2, 6.65), facecolor="white")
    fig.text(.05, .921, "DELIVERY PERFORMANCE    /    FOUR SIMULATED DEPOTS", weight="bold", color=teal)
    fig.text(.05, .835, f"Every route type improved, yet punctuality fell {abs(observed):.2f} points",
             weight="bold", size=19)
    fig.text(.05, .77, f"Remote routes grew from {shares[-1, 0]:.1f}% to {shares[-1, 1]:.1f}% "
             "of dispatches and had the lowest on-time rate in both periods.", size=12, color=muted)

    # Label both ends directly. The network row reverses the direction of all three routes.
    fig.text(.05, .66, "On-time delivery rate", size=13, weight="bold")
    fig.text(.335, .66, "●  P1", weight="bold", color=blue)
    fig.text(.403, .66, "◆  P2", weight="bold", color=teal)
    left = fig.add_axes([.05, .205, .425, .40])
    left.axis("off")
    left.set(xlim=(47, 109), ylim=(-.45, 3.5))
    left.axhline(.55, color="#DFE6E9")
    for row, label in zip((3, 2, 1, 0), (*ROUTES, "All"), strict=True):
        a, b = results[label][1][:2]
        left.text(47, row, label if row else "Network", va="center", weight="bold" if not row else "normal")
        left.plot([a, b], [row] * 2, color="#9FB1BD", lw=2.2)
        for value, marker, color in ((a, "o", blue), (b, "D", teal)):
            on_left = value == min(a, b)
            left.plot(value, row, marker, color=color, markersize=7)
            left.text(value + (-1.6 if on_left else 1.6), row, f"{value:.2f}%",
                      ha="right" if on_left else "left", va="center", color=color, weight="bold")

    fig.text(.55, .66, "Dispatch mix", size=13, weight="bold")
    palette = [ink, "#537489", "#AA492F"]
    for i, (route, color) in enumerate(zip(ROUTES, palette, strict=True)):
        fig.text(.685 + .093 * i, .66, f"■  {route}", size=10, weight="bold", color=color)
    right = fig.add_axes([.55, .381, .40, .224])
    right.axis("off")
    right.set(xlim=(-10, 100), ylim=(-.5, 1.5))
    for period in (0, 1):
        right.text(-10, 1 - period, f"P{period+1}", va="center", weight="bold")
        offset = 0
        for share, color in zip(shares[:, period], palette, strict=True):
            right.barh(1 - period, share, left=offset, height=.66, color=color, edgecolor="white")
            right.text(offset + share / 2, 1 - period, f"{share:.1f}%", color="white", va="center",
                       ha="center", weight="bold", size=10)
            offset += share
    fig.text(.55, .307, f"P2 at the P1 mix     {fixed:.2f}%", size=13, weight="bold")
    fig.text(.55, .237, f"Within routes   {within:+.2f} pp", weight="bold", color=teal)
    fig.text(.77, .237, f"Mix   {mix:+.2f} pp", weight="bold", color=rust)
    fig.text(.05, .073, f"P1 covers {counts[0]:,} dispatches and P2 covers {counts[2]:,}. "
             "Standardization uses P1 shares for all 12 depot and route pairs.  pp = percentage points.",
             color=muted, size=10)
    fig.savefig(OUT / "decision.png", dpi=145, metadata={"Software": "Matplotlib"})
    plt.close(fig)


def main():
    if not __debug__:
        raise RuntimeError("Enable Python assertions to run the audits")
    records = list(generate())
    data = validate(records)
    test_cases(records, data)
    OUT.mkdir(exist_ok=True)
    results = summarize(data)
    draw(results)
    print((OUT / "summary.csv").read_text(encoding="utf-8").splitlines()[1])
    print("Passed denominator, support, time window, reversal and exact decomposition tests.")


if __name__ == "__main__":
    main()
