"""Audit one-sided conformal promises when order mix and production speeds change."""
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


SOURCE = np.array([.70, .20, .10])
TARGET = np.array([.20, .30, .50])
FAMILIES = np.array(["Standard", "Custom", "Oversize"])
RULES = ["pooled", "weighted", "family"]
GOAL = .90


def sample(rng, n, mix):
    family = rng.choice(3, size=n, p=mix)
    lots = rng.integers(1, 13, n)
    hours = (np.array([10, 18, 30])[family] + 1.1 * lots
             + np.array([1.5, 4, 10])[family] * rng.gamma(2., 1., n))
    return family, lots, hours


def design(family, lots):
    return np.column_stack((np.eye(3)[family], lots))


def quantile(scores, weights, future_mass):
    """The unseen score contributes its full weight at positive infinity."""
    ordered = np.argsort(scores)
    cumulative = weights[ordered].cumsum()
    index = np.searchsorted(cumulative, GOAL * (cumulative[-1] + future_mass))
    return scores[ordered[index]] if index < len(scores) else np.inf


def corrections(family, scores):
    # TARGET/SOURCE multiplied by 14 makes every mass an exact integer.
    mass = np.rint(TARGET / SOURCE * 14).astype(int)
    assert np.allclose(mass * SOURCE, 14 * TARGET)
    ones = np.ones(len(scores), dtype=int)
    pooled = quantile(scores, ones, 1)
    rows = []
    for k in range(3):
        sub = family == k
        weighted = quantile(scores, mass[family], mass[k])
        local = quantile(scores[sub], ones[sub], 1) if sub.any() else np.inf
        rows.append([pooled, weighted, local])
    return np.asarray(rows)


def audit(scores, family, limits):
    # Independent order statistic on explicitly replicated observations.
    for k, future in enumerate((4, 21, 70)):
        expanded = np.repeat(scores, np.array([4, 21, 70])[family])
        for m, (values, count) in enumerate([(scores, 1), (expanded, future), (scores[family == k], 1)]):
            ordered = np.sort(np.r_[values, np.full(count, np.inf)])
            assert ordered[int(np.ceil(.9*len(ordered)))-1] == limits[k, m]
    assert np.isinf(quantile(np.arange(8), np.ones(8), 1))
    assert quantile(np.arange(9), np.ones(9), 1) == 8
    assert np.isinf(corrections(np.zeros(10, dtype=int), np.arange(10))[-1, -1])
    assert np.isinf(quantile(np.arange(10), np.ones(10), 100))


def plot(rows):
    fig = page("Production planning   /   Promise dates", "A 90% promise can still miss large orders",
               "5,000 test orders   ·   Oversize share rises from 10% to 50%   ·   Same fitted production model throughout")
    colors = [DIM, RUST, TEAL]
    for panel, (left, title) in enumerate([(.092, "On time after the mix change"),
                                          (.58, "On time after an extra six hours on oversize work")]):
        ax = fig.add_axes([left, .27, .36, .375])
        ax.set_title(title, loc="left", pad=15, size=11.5)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color=RULE)
        ax.axhline(90, color=INK, lw=1.3, ls="--", zorder=.9)
        for i, name in enumerate(RULES):
            vals = [r[4] for r in rows if r[0] == ("slow" if panel else "mix") and r[1] == name]
            ax.scatter(np.arange(4)+(i-1)*.19, vals, s=75, color=colors[i],
                       label=["Pooled", "Mix weighted", "By family"][i], marker=["s","^","o"][i])
        ax.set_xticks(range(4), ["Overall", *FAMILIES])
        ax.set(xlim=(-.5, 3.5), ylim=(50, 103))
        ax.set_yticks(range(50, 101, 10), [f"{n}%" for n in range(50, 101, 10)])
        if not panel:
            fig.legend(*ax.get_legend_handles_labels(), loc="center", bbox_to_anchor=(.5, .143),
                       ncol=3, frameon=False)
    finish(fig, "Dashed lines mark the 90% target. Each promise is fixed before the order finishes. The slowdown changes only the realized duration.")


def main():
    rng = np.random.default_rng(27027)
    fit, cal, test = [sample(rng, n, mix) for n, mix in
                      [(1800, SOURCE), (1500, SOURCE), (5000, TARGET)]]
    beta = np.linalg.lstsq(design(*fit[:2]), fit[2], rcond=None)[0]
    def residual(data):
        return data[2] - design(*data[:2]) @ beta
    score = residual(cal)
    limits = corrections(cal[0], score)
    audit(score, cal[0], limits)
    save("orders", "split id family lots hours",
         ((label, j, FAMILIES[f], q, y) for label, batch in zip(("fit", "calibration", "test"), (fit, cal, test))
          for j, (f, q, y) in enumerate(zip(*batch))))
    save("limits", "family source_share target_share calibration_n pooled_h weighted_h family_h",
         ((FAMILIES[i], SOURCE[i], TARGET[i], sum(cal[0] == i), *limits[i]) for i in range(3)))
    k, lots, hours = test
    quotes = (design(k, lots) @ beta)[:, None] + limits[k]
    slow = hours + 6*(k == 2)
    assert np.all(np.isfinite(quotes)) and np.all(quotes > 0)
    save("promises", "id family actual_h slower_h pooled_h weighted_h family_h",
         ((j, FAMILIES[f], y, z, *quotes[j]) for j, (f, y, z) in enumerate(zip(k, hours, slow))))
    rows = []
    for label, actual in [("mix", hours), ("slow", slow)]:
        for m, rule in enumerate(RULES):
            for i, family in enumerate(["All", *FAMILIES]):
                mask = np.ones(len(k), bool) if not i else k == i-1
                q = quotes[mask, m]
                lag = actual[mask] - q
                rows.append((label, rule, family, len(q), 100*np.mean(lag <= 0), q.mean(),
                             np.maximum(lag, 0).mean(), np.maximum(-lag, 0).mean()))
    save("coverage", "scenario rule family n on_time_pct promise_h late_h_per_order slack_h_per_order", rows)
    # Independent calibration and test draws condition on the frozen training fit.
    repeats = []
    for rep in range(200):
        c, t = sample(rng, 1500, SOURCE), sample(rng, 1200, TARGET)
        widths = corrections(c[0], residual(c))[t[0]]
        ok = residual(t)[:, None] <= widths
        repeats.append((rep, *ok.mean(axis=0), *ok[t[0] == 2].mean(axis=0)))
    save("replications", "rep pooled weighted family oversize_pooled oversize_weighted oversize_family", repeats)
    print("Repeated coverage", np.mean(repeats, axis=0)[1:])
    plot(rows)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions to run this audit")
    OUT.mkdir(exist_ok=True)
    main()
