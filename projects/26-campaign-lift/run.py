"""Estimate a one-market promotion against holdout-tested synthetic controls."""
import csv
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


FIT, PRE, END = 78, 104, 120
MARGIN, SPEND = 36, 55_000
DONORS = list(range(1, 21))
PENALTIES = (.0005, .005, .05, .5)


def simulate():
    rng = np.random.default_rng(26037)
    t = np.arange(END)
    weekly = 125 * np.cos(t * 2 * np.pi / 52) + 1.6 * t + rng.normal(0, 38, END)
    local = rng.normal(size=(END, 4))
    for i in range(1, END):
        local[i] += .75 * local[i-1]
    controls = (1000 + weekly[:, None] + rng.normal(0, 75, 20)
                + local @ rng.normal(0, 38, (4, 20)) + rng.normal(0, 24, (END, 20)))
    untreated = controls[:, :3] @ [.48, .33, .19] + rng.normal(0, 16, END)
    base = np.rint(np.column_stack((untreated, controls))).astype(int)
    effect = np.rint(85 + 62 * np.exp(-np.arange(END-PRE)/9)).astype(int)
    clean = base.copy()
    clean[PRE:, 0] += effect
    spill = clean.copy()
    spill[PRE:, 1:3] += np.rint(.65 * effect[:, None]).astype(int)
    assert (base > 0).all() and np.array_equal(clean[:PRE], spill[:PRE])
    return base, clean, spill


def fit(x, y, penalty):
    """Solve the strictly convex problem by adding and dropping active donors."""
    center = x.mean(axis=1)
    x, y = (x - center[:, None]) / 100, (y - center) / 100
    gram = x.T @ x / len(y) + penalty * np.eye(x.shape[1])
    target = x.T @ y / len(y)
    w = np.full(len(target), 1/len(target))
    active = np.ones(len(w), dtype=bool)
    for _ in range(500):
        # Solve on the current face subject to sum(w) = 1.
        size = active.sum()
        lhs = np.ones((size+1, size+1))
        lhs[:-1, :-1] = gram[np.ix_(active, active)]
        lhs[-1, -1] = 0
        proposed = np.zeros_like(w)
        proposed[active] = np.linalg.solve(lhs, np.r_[target[active], 1])[:-1]
        if proposed.min() < -1e-12:
            bad = proposed < -1e-12
            step = np.min(w[bad] / (w[bad] - proposed[bad]))
            w += step * (proposed - w)
            active = w > 1e-12
            w[~active] = 0
            continue
        w = np.maximum(proposed, 0)
        grad = gram @ w - target
        if grad @ w - grad.min() < 1e-10:
            break
        active[np.argmin(grad)] = True
    grad = gram @ w - target
    # Every feasible vertex has nonnegative directional derivative at the optimum.
    assert grad @ w - grad.min() < 1e-8 and w.min() >= 0 and abs(w.sum()-1) < 1e-10
    return w


def rms(x):
    return np.sqrt(np.mean(x*x))


def design(before, target, pool):
    assert before.shape[0] == PRE and target not in pool
    x, y = before[:, pool], before[:, target]
    losses = []
    for penalty in PENALTIES:
        weights = fit(x[:FIT], y[:FIT], penalty)
        losses.append(rms(y[FIT:] - x[FIT:] @ weights))
    penalty = PENALTIES[np.argmin(losses)]
    return fit(x, y, penalty), penalty, losses


def plot(observed, path, outcomes):
    title = "Nearby markets can reverse the campaign decision"
    fig = page("Marketing science   /   Geographic controls", title,
               "One promoted market   ·   104 weeks before launch   ·   16 weeks of advertising   ·   $36 per incremental order")
    ax = fig.add_axes([.09, .25, .405, .39])
    ax.set_title("Weekly orders in the featured market", loc="left", pad=14, size=12)
    ax.grid(axis="y", color=RULE)
    weeks = np.arange(PRE-20, END)
    ax.axvspan(PRE+.5, END+.5, color="#E1F3F1")
    ax.plot(weeks+1, observed[weeks, 0], color=INK, lw=2, label="Observed")
    ax.plot(weeks+1, path[weeks], color=TEAL, lw=2, ls="--", label="Synthetic control")
    ax.set(xlim=(weeks[0]+1, END), xlabel="Week   ·   shading marks the campaign")
    ax.legend(ncol=2, loc="upper left", bbox_to_anchor=(0, -.24), frameon=False, fontsize=10)
    ax = fig.add_axes([.675, .25, .25, .39])
    ax.set_title("Net contribution after media cost", loc="left", pad=14, size=12)
    ax.axvline(0, color=INK, lw=1)
    nums = np.array([outcomes[k] for k in ("truth", "synthetic", "spill", "exclusion")])/1000
    ax.barh(range(4), nums, color=[DIM, TEAL, RUST, TEAL], height=.5)
    ax.set_yticks(range(4), ["Known effect", "Clean controls", "Spillover", "Exclude neighbors"])
    limit = max(abs(nums))*1.45
    ax.set(xlim=(-limit, limit), ylim=(3.55, -.55), xlabel="Thousands of USD")
    for i, n in enumerate(nums):
        ax.text(n + np.sign(n)*limit*.035, i, f"{n:+.1f}", va="center",
                ha="left" if n > 0 else "right", weight="bold")
    finish(fig, "The spillover scenario adds 65% of the focal lift to each of two nearby markets. All four bars use the same $55,000 campaign cost.")


def main():
    base, clean, spill = simulate()
    before = clean[:PRE]
    weights, penalty, losses = design(before, 0, DONORS)
    save("validation", "penalty holdout_rmse selected",
         ((p, loss, int(p == penalty)) for p, loss in zip(PENALTIES, losses)))
    save("markets", "week phase market orders orders_with_spillover",
         ((t+1, "fit" if t < FIT else "validation" if t < PRE else "campaign", m, clean[t, m], spill[t, m])
          for t in range(END) for m in range(21)))
    chosen = clean[:, 1:] @ weights
    contaminated = spill[:, 1:] @ weights
    assert np.allclose(chosen[:PRE], contaminated[:PRE])
    away, _, _ = design(before, 0, DONORS[2:])
    safe = spill[:, 3:] @ away
    avg = clean[:, 1:].mean(axis=1)
    avg += (clean[:PRE, 0] - avg[:PRE]).mean()
    paths = dict(truth=base[:, 0], average=avg, synthetic=chosen, spill=contaminated, exclusion=safe)
    save("paths", "week actual " + " ".join(paths),
         ((t+1, clean[t, 0], *(path[t] for path in paths.values())) for t in range(END)))
    true_lift = (clean[PRE:, 0] - base[PRE:, 0]).sum()
    rows, outcomes = [], {}
    for name, path in paths.items():
        delta = clean[:, 0] - path
        lift = delta[PRE:].sum()
        net = lift * MARGIN - SPEND
        outcomes[name] = net
        rows.append((name, rms(delta[:PRE]), lift, lift - true_lift, net, int(net > 0)))
    save("decision", "method pre_rmse added_orders order_error net_usd covers_cost", rows)
    assert np.isclose(outcomes["synthetic"] - outcomes["spill"],
                      weights[:2].sum() * (spill[PRE:, 1] - clean[PRE:, 1]).sum() * MARGIN)
    # All placebo donors are untreated, even when the original focal market is omitted.
    ratios = []
    for m in range(21):
        pool = [k for k in DONORS if k != m]
        w, _, _ = design(before, m, pool) if m else (weights, penalty, losses)
        gap = clean[:, m] - clean[:, pool] @ w
        ratios.append((m, rms(gap[:PRE]), rms(gap[PRE:]), rms(gap[PRE:])/rms(gap[:PRE])))
    save("placebos", "market pre_rmse post_rmse ratio", ratios)
    sensitivity = []
    for m in DONORS:
        pool = [k for k in DONORS if k != m]
        w, _, _ = design(before, 0, pool)
        net = (clean[PRE:, 0] - clean[PRE:, pool] @ w).sum()*MARGIN-SPEND
        sensitivity.append((m, weights[m-1], net))
    save("donors", "market weight net_without_market_usd", sensitivity)
    x = np.array([[100, 0], [0, 100]])
    assert np.allclose(fit(x, np.array([150, 0]), .01), [1, 0])
    assert np.allclose(fit(x, np.array([50, 50]), .01), [.5, .5])
    print("Estimated focal contribution in USD", round(outcomes["synthetic"], 2))
    print("Donor omissions", min(r[-1] for r in sensitivity), max(r[-1] for r in sensitivity))
    plot(clean, chosen, outcomes)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions to run this audit")
    OUT.mkdir(exist_ok=True)
    main()
