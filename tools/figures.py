"""Rebuild the seven decision figures from checked CSV exports."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

PROJECTS = Path(__file__).resolve().parents[1] / "projects"
INK, TEAL, RED, GRAY, BLUE = "#152D42", "#04786C", "#B64832", "#536679", "#366F9F"
GRID = "#DFE6E9"
plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": INK, "font.size": 11,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
                     "axes.spines.bottom": False, "xtick.color": GRAY, "ytick.color": INK,
                     "axes.labelcolor": GRAY, "xtick.major.size": 0, "ytick.major.size": 0})


def folder(number):
    match, = PROJECTS.glob(f"{number:02}-*")
    return match / "results"


def read(number, name):
    return pd.read_csv(folder(number) / (name + ".csv"))


def frame(kicker, title, subtitle):
    fig = plt.figure(figsize=(12.8, 6.5), facecolor="white")
    fig.text(0.052, 0.922, kicker.upper(), weight="bold", color=TEAL, size=11)
    fig.text(0.052, 0.839, title, weight="bold", size=21)
    fig.text(0.052, 0.778, subtitle, size=12, color=GRAY)
    return fig


def chart(fig, bounds, orient="x"):
    ax = fig.add_axes(bounds)
    ax.set_axisbelow(True)
    ax.grid(axis=orient, lw=0.8, color=GRID)
    return ax


def save(fig, number, note):
    fig.text(0.052, 0.054, note, size=10, color=GRAY)
    fig.text(0.95, 0.054, "SIMULATED DATA", size=9, ha="right", color=TEAL, weight="bold")
    fig.savefig(folder(number) / "decision.png", dpi=140, facecolor="white", metadata={"Software": "Matplotlib"})
    plt.close(fig)


def dispatch():
    data = read(1, "policies")
    fig = frame("Warehouse operations    /    Paired shift simulation",
                "Packing capacity matters most on surge days",
                "Mean daily cost difference vs. the current shift in USD. Positive values indicate savings.")
    ax = chart(fig, [0.20, 0.2, 0.71, 0.48])
    for index, load in enumerate(["Normal", "Surge"]):
        subset = data[(data.load == load) & (data.policy != "Current")]
        x = subset.saved_usd
        y = np.arange(3) + index * 0.26
        ax.errorbar(x, y, xerr=[x - subset.low, subset.high - x], fmt="o",
                    label=load if not index else "25% more demand", ms=8, lw=2.4,
                    capsize=5, color=[BLUE, TEAL][index])
        for yy, row in zip(y, subset.itertuples()):
            ax.text(row.high + 19, yy, f"{row.saved_usd:+,.0f}", va="center", weight="bold")
    ax.set_yticks(np.arange(3) + 0.13, subset.policy)
    ax.set_xlim(-240, 875)
    ax.set_ylim(2.65, -0.4)
    ax.axvline(0, color=GRAY, linewidth=1.1)
    ax.legend(loc="upper center", bbox_to_anchor=(0.56, 1.17), frameon=False, ncols=2)
    save(fig, 1, "72 matched shifts per demand scenario. Whiskers show paired 95% bootstrap intervals.")


def stock():
    data = read(2, "reconciliation")
    d = data.nlargest(6, "exposure_cents").sort_values("exposure_cents")
    fig = frame("Inventory controls    /    Cycle count triage",
                "Resolve posting delays before ordering recounts",
                "Largest residual discrepancies after all day-60 movements post. Gross exposure in USD.")
    ax = chart(fig, [0.205, 0.186, 0.69, 0.511])
    ax.barh(d.sku + "   /   " + d.site, d.exposure_cents / 100, color=TEAL, height=0.55)
    for i, row in enumerate(d.itertuples()):
        ax.text(row.exposure_cents / 100 + 6, i, f"${row.exposure_cents / 100:,.2f}   ({row.residual:+} units)",
                va="center", weight="bold", size=10)
    ax.set_xlim(0, d.exposure_cents.max() / 100 * 1.32)
    save(fig, 2, "Exposure equals the absolute unit discrepancy times the assumed item cost. Its sign is shown in units.")


def service():
    data = read(3, "sla").iloc[::-1]
    fig = frame("Service operations    /    Business-hour compliance",
                "Connectivity leads in volume of breaches",
                "Sync errors have the highest breach rate. The two measures point to different priorities.")
    for j, (field, name, limit, color) in enumerate([("breaches", "Breaches", 222, BLUE),
                                                     ("rate", "Within-category breach rate", 0.78, TEAL)]):
        ax = chart(fig, [0.18 + j * 0.42, 0.19, 0.34, 0.49])
        ax.set_title(name, loc="left", pad=12, size=12, weight="bold")
        ax.barh(data.issue, data[field], color=color, height=0.55)
        ax.set_xlim(0, limit)
        if j:
            ax.tick_params(labelleft=False)
            ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.0%}"))
        for i, val in enumerate(data[field]):
            label = f"{val:.1%}" if j else str(val)
            ax.text(val + limit * 0.025, i, label, va="center", weight="bold")
    save(fig, 3, "1,800 resolved tickets. Reopened cases carry over their prior budget consumption.")


def pipeline():
    data = read(9, "checkpoints")
    fig = frame("Data engineering    /    Incremental receipts",
                "Late revisions change value while counts stay flat",
                "The last batch raised the value by $2,019.85 while the active receipt count held at 2,737.")
    ax = chart(fig, [0.11, 0.195, 0.80, 0.48], "y")
    for field, offset, color, label in [("raw", -0.17, BLUE, "Input rows"),
                                          ("accepted", 0.17, TEAL, "Current receipts")]:
        bars = ax.bar(data.batch + offset, data[field], width=0.30, label=label, color=color)
        ax.bar_label(bars, labels=[f"{v:,.0f}" for v in data[field]], padding=5, weight="bold")
    ax.set_xticks(data.batch, [f"Batch {i}" for i in data.batch])
    ax.set_ylim(0, 4450)
    ax.legend(frameon=False, loc="upper left", ncols=2)
    save(fig, 9, "The fourth batch includes corrections and repeated versions. Replaying any batch preserves all totals.")


def mining():
    variants = read(10, "variants")
    fig = frame("Procurement    /    Invoice event paths",
                "A second approval closes the gap in median pay time",
                "Hours from invoice arrival to payment. Each dot pair marks the median and 90th percentile.")
    ax = chart(fig, [0.30, 0.19, 0.61, 0.49])
    for j, row in enumerate(variants.itertuples()):
        ax.hlines(j, row.median_hours, row.p90_hours, color=GRID, lw=6)
        for v, color in [(row.median_hours, TEAL), (row.p90_hours, BLUE)]:
            ax.scatter(v, j, color=color, s=95, zorder=3)
            ax.text(v, j - 0.23, f"{v:.0f}h", ha="center", color=color, weight="bold")
    ax.set_yticks(range(4), ["Single invoice", "Single + reapproval", "Split invoice", "Split + reapproval"])
    ax.set_ylim(3.45, -0.64)
    ax.set_xlim(0, 330)
    save(fig, 10, "750 purchase orders and 1,213 invoices. Receipts are allocated in invoice arrival order.")


def margin():
    raw = read(11, "bridge_cents")
    d = raw[["Volume", "Mix", "Price", "Cost", "Returns"]].sum() / 100000
    base = raw.Q1.sum() / 100000
    fig = frame("Commercial analytics    /    Quarterly contribution",
                "Sales grew, yet contribution fell by $166,380",
                "Quarterly bridge in thousands of USD. Higher costs and a shift in product mix absorbed the volume gain.")
    ax = chart(fig, [0.099, 0.19, 0.82, 0.515], "y")
    running = base
    for i, change in enumerate([base, *d, raw.Q2.sum() / 100000]):
        boundary = i in (0, 6)
        before = 0 if boundary else running
        after = change if boundary else before + change
        color = INK if boundary else TEAL if change > 0 else RED
        ax.bar(i, abs(after - before), bottom=min(before, after), color=color, width=0.70)
        text = f"{after:,.0f}" if boundary else f"{change:+,.0f}"
        ax.text(i, max(before, after) + 50, text, ha="center", weight="bold", color=color)
        if i < 6:
            ax.plot([i + 0.35, i + 0.65], [after, after], color=GRAY, lw=0.8, ls="--")
        running = after
    ax.set_xticks(range(7), ["Q1", *d.index, "Q2"])
    ax.set_ylim(0, 2630)
    save(fig, 11, "Each SKU reconciles in cents. The bridge uses Q1 unit contribution to value changes in volume and mix.")


def experiment():
    data = read(12, "calibration")
    fig = frame("Experimentation    /    Matched routes",
                "A detectable improvement can leave profit uncertain",
                "Share of trials that detect a difference or clear the financial threshold, by true effect size.")
    ax = chart(fig, [0.11, 0.235, 0.80, 0.465], "y")
    for field, color, label in [("reject_zero", BLUE, "Detect any difference"),
                                ("approve", TEAL, "Lower bound exceeds cost")]:
        ax.plot(data.effect_pp, data[field], "o-", lw=2.7, ms=8, color=color, label=label)
    ax.axvline(0.75, color=GRAY, ls="--", linewidth=1)
    ax.text(0.71, 0.77, "Break-even", ha="right", color=GRAY)
    ax.set_xticks(data.effect_pp)
    ax.set_xlabel("Reduction in failed deliveries (percentage points)", labelpad=9)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.0%}"))
    ax.legend(frameon=False, loc="lower right")
    save(fig, 12, "2,500 simulations at each of five effect sizes. Each experiment uses 60 matched pairs of routes.")


if __name__ == "__main__":
    for draw in (dispatch, stock, service, pipeline, mining, margin, experiment):
        draw()
