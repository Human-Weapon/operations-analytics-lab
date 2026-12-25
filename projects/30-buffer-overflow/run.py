"""Estimate first overflow with a mixture of tilted paths and an exact queue recursion."""
from collections import defaultdict
import csv
from itertools import product
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


OUT = Path(__file__).resolve().parent / "results"
INK, TEAL, RUST, DIM, RULE = "#132E45", "#00776D", "#B04B26", "#516679", "#D8E2E7"


def save(name, header, rows):
    with (OUT / (name + ".csv")).open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header.split())
        for row in rows:
            writer.writerow([round(float(x), 7) if isinstance(x, (float, np.floating)) else x
                             for x in row])


def page(kicker, title, subtitle):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK,
                         "axes.labelcolor": DIM, "axes.titlecolor": INK, "axes.titleweight": "bold",
                         "axes.spines.top": False, "axes.spines.bottom": False,
                         "axes.spines.right": False, "axes.spines.left": False,
                         "xtick.color": DIM, "ytick.color": DIM, "xtick.major.size": 0,
                         "ytick.major.size": 0, "text.parse_math": False})
    fig = plt.figure(figsize=(13.8, 6.9), facecolor="white")
    fig.text(.05, .922, kicker.upper(), color=TEAL, weight="bold")
    fig.text(.95, .922, "SIMULATED DATA", color=TEAL, weight="bold", ha="right", size=10)
    fig.text(.05, .832, title, weight="bold", size=20)
    fig.text(.05, .765, subtitle, color=DIM, size=12)
    return fig


def finish(fig, note):
    fig.text(.05, .054, note, color=DIM, size=10.5)
    fig.savefig(OUT / "decision.png", dpi=145, metadata={"Software": "Matplotlib"})
    plt.close(fig)


TICKS, P, Q = 60, .29, .71
TARGET, RENT = 10, 120
CAPACITIES = np.arange(9, 29)
LIMIT, RUNS, SIZE = 15, 100, 5000


def overflow(capacity, rho, steps=TICKS):
    """Propagate surviving mass, retaining the previous arrival state."""
    states = {(0, 1): P, (0, 0): 1-P}
    first = []
    for _ in range(steps):
        later, hit = defaultdict(float), 0.
        for (queue, previous), mass in states.items():
            high = (1-rho)*P + rho*previous
            later[max(0, queue-1), 0] += (1-high)*mass
            if queue == capacity:
                hit += high*mass
            else:
                later[queue+1, 1] += high*mass
        first.append(hit)
        states = later
        assert abs(sum(states.values()) + sum(first) - 1) < 1e-12
    return np.array(first)


def score(high, capacity, tilted):
    """Weight the stopped prefix under the mixture, integrating out its switch time."""
    steps, n = high.shape
    backlog = np.zeros(n, dtype=int)
    stop = np.zeros(n, dtype=int)
    suffix_sum = np.zeros(n)
    weight = np.ones(n)
    for tick, arrived in enumerate(high, 1):
        backlog = np.maximum(0, backlog + np.where(arrived, 1, -1))
        crossed = (stop == 0) & (backlog > capacity)
        stop[crossed] = tick
        if tilted:
            ratio = np.where(arrived, Q/P, (1-Q)/(1-P))
            suffix_sum = (1 + suffix_sum)*ratio
            weight[crossed] = steps/(steps-tick + suffix_sum[crossed])
    return stop, weight*(stop > 0)


def audit():
    # Exhaust the eight-step space using explicit probabilities of all full paths.
    n = 8
    paths = np.array(list(product((0, 1), repeat=n)))
    tilted = np.where(np.arange(n)[None, :] >= np.arange(n)[:, None], Q, P)
    proposal = np.where(paths[:, None, :], tilted, 1-tilted).prod(axis=2).mean(axis=1)
    original = np.where(paths, P, 1-P).prod(axis=1)
    assert np.isclose(proposal.sum(), 1) and np.isclose(original.sum(), 1)
    for cap in range(n+1):
        stop, weighted = score(paths.T, cap, True)
        exact = overflow(cap, 0., n)
        for t, mass in enumerate(exact, 1):
            assert abs(mass - original[stop == t].sum()) < 1e-13
            assert abs(mass - proposal[stop == t] @ weighted[stop == t]) < 1e-13
    assert overflow(n, .25, n).sum() == 0
    assert abs(overflow(n-1, .25, n).sum() - P*(.75*P+.25)**(n-1)) < 1e-13


def trial(rng, tilted):
    switch = rng.integers(0, TICKS, SIZE) if tilted else np.full(SIZE, TICKS)
    prob = np.where(np.arange(TICKS)[:, None] >= switch, Q, P)
    high = rng.random(prob.shape) < prob
    stop, contributions = score(high, LIMIT, tilted)
    if tilted:
        # Since Q = 1-P, one suffix from the last empty queue has this likelihood ratio.
        assert contributions.max() <= TICKS*(P/Q)**(LIMIT+1) + 1e-14
    ppm = contributions*1e6
    traces = [(j, switch[j]+1 if tilted else "", "".join(high[:, j].astype(int).astype(str)),
               stop[j], ppm[j]) for j in range(30)]
    return int((stop > 0).sum()), ppm.mean(), ppm.std(ddof=1)/np.sqrt(SIZE), traces


def plot(curves, estimates, truth):
    fig = page("Batch processing   /   Rare events", "Bursts change how much queue space the line needs",
               "60 intervals per shift   ·   Same average inflow   ·   Limit of 10 shifts with overflow per million")
    ax = fig.add_axes([.106, .25, .344, .395])
    ax.set_title("Exact first-overflow probability", loc="left", size=12, pad=14)
    for vals, name, color in zip(curves, ["Independent", "Bursty"], [TEAL, RUST]):
        ax.semilogy(CAPACITIES, vals, lw=2.2, color=color, label=name)
        k = np.flatnonzero(vals <= TARGET)[0]
        ax.scatter(CAPACITIES[k], vals[k], color=color, zorder=3)
        ax.annotate(f"{CAPACITIES[k]} slots", (CAPACITIES[k], vals[k]), xytext=(-8, -16),
                    textcoords="offset points", color=color, weight="bold", size=10, ha="right")
    ax.axhline(TARGET, color=INK, lw=1, ls="--")
    ax.set_xticks([9, 12, 15, 18, 21, 23, 26, 28])
    ax.set(xlabel="Buffer slots", ylim=(.000003, 120000), ylabel="Affected shifts per million")
    ax.set_yticks([.00001, .001, .1, 10, 1000, 100000],
                  ["0.00001", "0.001", "0.1", "10", "1,000", "100,000"])
    ax.legend(frameon=False, loc="lower left", fontsize=10)
    ax = fig.add_axes([.583, .25, .355, .395])
    ax.set_title("100 importance estimates for 15 slots", loc="left", pad=14, size=12)
    ax.axhline(truth, ls="--", color=INK, lw=1.2, zorder=.8)
    ax.scatter(np.arange(1, RUNS+1), estimates, color=TEAL, s=18)
    ax.set(xlim=(0, RUNS+1), xlabel="Run number   ·   5,000 paths per run", ylabel="Affected shifts per million")
    ax.grid(axis="y", color=RULE, zorder=0)
    ax.set_axisbelow(True)
    finish(fig, f"Left uses a logarithmic scale. The dashed line on the right marks the exact independent-arrivals rate of {truth:.3f} per million.")


def main():
    audit()
    curves, first, decisions = [], [], []
    for name, rho in [("independent", 0.), ("bursty", .25)]:
        risk = []
        for cap in CAPACITIES:
            hits = overflow(cap, rho)
            risk.append(hits.sum()*1e6)
            if cap == LIMIT:
                first.extend((name, t, m, cumulative) for t, (m, cumulative) in
                             enumerate(zip(hits*1e6, hits.cumsum()*1e6), 1))
        assert np.all(np.diff(risk) < 0) and risk[0] > TARGET > risk[-1]
        curves.append(np.array(risk))
        i = next(i for i, v in enumerate(risk) if v <= TARGET)
        decisions.append((name, rho, CAPACITIES[i], risk[i], risk[i-1], CAPACITIES[i]*RENT))
    save("capacity", "arrivals rho slots ppm previous_ppm annual_rent_usd", decisions)
    save("frontier", "slots independent_ppm bursty_ppm", zip(CAPACITIES, *curves))
    save("first_hit", "arrivals tick first_ppm cumulative_ppm", first)
    exact = curves[0][list(CAPACITIES).index(LIMIT)]
    rng = np.random.default_rng(30061)
    rows, samples, summary = [], [], []
    for name, tilted in [("ordinary", False), ("importance", True)]:
        estimates = []
        for rep in range(RUNS):
            hits, ppm, se, traces = trial(rng, tilted)
            estimates.append(ppm)
            rows.append((name, rep, SIZE, hits, ppm, se))
            if rep == 0:
                samples.extend((name, *row) for row in traces)
        vals = np.array(estimates)
        summary.append((name, exact, vals.mean(), vals.std(ddof=1),
                        np.sqrt(np.mean((vals-exact)**2)), (vals == 0).sum()))
    save("example_paths", "method path first_tilt_tick high_arrivals hit_tick contribution_ppm", samples)
    save("replications", "method run paths raw_hits estimate_ppm se_ppm", rows)
    save("comparison", "method truth_ppm mean_ppm sd_ppm rmse_ppm zero_runs", summary)
    print((OUT / "comparison.csv").read_text(encoding="utf-8"))
    print((OUT / "capacity.csv").read_text(encoding="utf-8"))
    plot(curves, estimates, exact)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions to run this audit")
    OUT.mkdir(exist_ok=True)
    main()
