"""Build an A3 decision sheet from the dispatch simulation's published ledgers."""
import csv
from pathlib import Path
from statistics import fmean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle

OUT = Path(__file__).resolve().parent / "results"
WIDTH, HEIGHT = 420 * 72 / 25.4, 297 * 72 / 25.4
NAVY, INK, MUTED = "#102e44", "#18394e", "#466173"
TEAL, MINT, PALE = "#066e64", "#e0f2ed", "#eef3f6"
BLUE, ORANGE, BORDER = "#2d6487", "#b75525", "#ccdae2"
POLICIES = ("Current", "Extra picker", "Extra packer", "Pre-sort")


def read_results():
    """Reconcile the figures used on the sheet with all eight daily series."""
    with (OUT / "policies.csv").open(encoding="utf-8", newline="") as handle:
        summary = {(row["load"], row["policy"]): {
            k: float(v) for k, v in row.items() if k not in ("load", "policy")
        } for row in csv.DictReader(handle)}
    with (OUT / "days.csv").open(encoding="utf-8", newline="") as handle:
        days = list(csv.DictReader(handle))
    for load in ("Normal", "Surge"):
        reference = summary[load, "Current"]
        for policy in POLICIES:
            subset = [r for r in days if (r["load"], r["policy"]) == (load, policy)]
            assert len(subset) == 72 and {int(r["day"]) for r in subset} == set(range(72))
            stats = summary[load, policy]
            for k in ("orders", "late_pct", "p90_min", "pick_wait", "pack_wait", "cost_usd"):
                assert abs(fmean(float(r[k]) for r in subset) - stats[k]) < .000051
            assert abs(reference["cost_usd"] - stats["cost_usd"] - stats["saved_usd"]) < .00016
    return summary


def draw(summary):
    plt.rcParams.update({"pdf.fonttype": 42, "font.family": "DejaVu Sans",
                         "text.parse_math": False, "axes.unicode_minus": False})
    fig = plt.figure(figsize=(420 / 25.4, 297 / 25.4), dpi=144)
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, WIDTH), ylim=(HEIGHT, 0))
    ax.set_axis_off()
    labels = []

    def text(x, y, label, size=11.5, color=INK, bold=False, align="left"):
        artist = ax.text(x, y, label, va="center", ha=align, size=size, color=color,
                         weight="bold" if bold else "normal")
        labels.append(artist)

    def block(x, y, width, height, fill):
        ax.add_patch(Rectangle((x, y), width, height, facecolor=fill, edgecolor="none"))

    def line(x1, y, x2, color=BORDER):
        ax.plot([x1, x2], [y, y], lw=.8, color=color, zorder=1)

    def section(x, y, label):
        block(x, y - 8, 4, 16, TEAL)
        text(x + 13, y, label, 15.2, NAVY, True)

    surge = {p: summary["Surge", p] for p in POLICIES}
    normal = {p: summary["Normal", p] for p in POLICIES}
    base, best = surge["Current"], surge["Extra packer"]
    right = WIDTH - 32

    # The headline distinguishes the simulated business case from the proposed test.
    block(0, 0, WIDTH, 104, NAVY)
    text(32, 23, "WAREHOUSE OPERATIONS    /    A3 DECISION REPORT    /    SYNTHETIC STUDY", 10.5, "#9edbd1", True)
    text(32, 55, "Test a third packer on surge shifts", 26, "white", True)
    text(32, 83, "Keep four pickers and two packers at normal volume. Test added capacity when demand rises 25%.",
         11.7, "#d8e8f0")
    block(737, 18, 1, 68, "#527083")
    text(760, 28, "MODELED SAVINGS PER SURGE SHIFT", 10.5, "#9edbd1", True)
    text(760, 59, f"${best['saved_usd']:,.2f}", 24, "white", True)
    text(760, 84, f"95% paired bootstrap interval   ${best['low']:,.2f} to ${best['high']:,.2f}", 11, "#d8e8f0")

    section(32, 132, "Current flow under surge demand")
    text(right, 132, "72 simulated shifts per load    /    480 scheduled minutes per shift", 11, MUTED, align="right")
    steps = [
        ("Release orders", f"{base['orders']:.2f} orders per shift", PALE, INK),
        ("Pick items", f"4 pickers   /   {base['pick_wait']:.2f} min in queue", "#e3eff6", INK),
        ("Pack orders", f"2 packers   /   {base['pack_wait']:.2f} min in queue", "#fbeadc", "#8a431e"),
        ("Dispatch", f"{base['late_pct']:.2f}% exceed 90 minutes", PALE, INK),
    ]
    step = (right - 32) / len(steps)
    for i, (name, detail, fill, color) in enumerate(steps):
        x = 32 + i * step
        end = x + step - 14
        contour = [(x, 154), (end, 154), (end + 12, 185), (end, 216), (x, 216)]
        if i:
            contour.append((x + 12, 185))
        ax.add_patch(Polygon(contour, facecolor=fill, edgecolor="none"))
        text(x + 24, 173, name, 13, color, True)
        text(x + 24, 197, detail, 11.4, color)
    text(32, 234, "The model treats packing completion as dispatch. An order is late when more than 90 minutes elapse from release. Queue times are daily means.", 10.8, MUTED)

    section(32, 267, "Which policy best protects service?")
    section(726, 267, "Where does the queue move?")
    text(32, 295, "Policy", 10.7, MUTED, True)
    text(167, 295, "Surge late rate  (0 to 40%)", 10.7, MUTED, True)
    for x, label in [(460, "Surge P90"), (572, "Surge cost"), (688, "Normal cost")]:
        text(x, 295, label, 10.7, MUTED, True, "right")
    line(32, 309, 691)
    for j, policy in enumerate(POLICIES):
        y = 330 + j * 35
        row = surge[policy]
        chosen = policy == "Extra packer"
        if chosen:
            block(28, y - 16, 666, 32, MINT)
        color = TEAL if chosen else INK
        text(32, y, policy, 11.6, color, chosen)
        block(167, y - 4, 122, 8, "#dfe8eb")
        block(167, y - 4, 122 * row["late_pct"] / 40, 8, TEAL if chosen else BLUE)
        text(361, y, f"{row['late_pct']:.2f}%", 11.6, color, chosen, "right")
        text(460, y, f"{row['p90_min']:.2f} min", 10.9, color, chosen, "right")
        text(572, y, f"${row['cost_usd']:,.2f}", 11.5, color, chosen, "right")
        text(688, y, f"${normal[policy]['cost_usd']:,.2f}", 11.5, color, chosen, "right")
    line(32, 455, 691)
    text(32, 471, "Daily means. P90 is the daily 90th percentile of release-to-dispatch time. Costs are USD per shift.", 10.2, MUTED)

    block(726, 291, 13, 8, BLUE)
    text(746, 295, "Pick wait", 10.6, MUTED)
    block(811, 291, 13, 8, ORANGE)
    text(832, 295, "Pack wait", 10.6, MUTED)
    text(right, 295, "Minutes per order at surge", 10.6, MUTED, align="right")
    for j, policy in enumerate(POLICIES[:3]):
        y = 330 + j * 35
        row = surge[policy]
        text(726, y, policy, 11.2, TEAL if j == 2 else INK, j == 2)
        start = 824
        for key, color in [("pick_wait", BLUE), ("pack_wait", ORANGE)]:
            value = row[key]
            length = 5.0 * value
            block(start, y - 11, length, 22, color)
            if length >= 36:
                text(start + length / 2, y, f"{value:.2f}", 10.2, "white", True, "center")
            else:
                text(start + length + 6, y, f"{value:.2f}", 10.1, color, True)
            start += length
    text(726, 436, "Adding a picker shifts waiting downstream.", 11.4, INK, True)
    text(726, 456, f"A third packer cuts the mean packing queue from {base['pack_wait']:.2f} to", 11.1)
    text(726, 472, f"{best['pack_wait']:.2f} minutes while the picking queue stays unchanged.", 11.1)

    block(32, 494, right - 32, 43, MINT)
    text(45, 515, "Cost trade-off", 12, TEAL, True)
    advantage = surge["Pre-sort"]["cost_usd"] - best["cost_usd"]
    premium = -normal["Extra packer"]["saved_usd"]
    text(163, 515, f"At surge volume, the extra packer costs ${advantage:.2f} less per shift than pre-sort. At normal volume, the same hire adds ${premium:.2f} versus current staffing.", 11.25, INK)

    section(32, 566, "Proposed pilot")
    section(537, 566, "Control plan and stop rules")
    text(right, 566, "Illustrative thresholds for the pilot", 10.5, MUTED, align="right")
    for j, (stage, detail1, detail2) in enumerate([
        ("Design", "Match 12 pairs of surge shifts on expected orders",
         "and order size. Randomize the extra packer within pairs."),
        ("Measure", "Time each handoff. Compare late rates, overtime and",
         "incremental costs within each pair of shifts."),
        ("Review", "Estimate paired savings and a 95% bootstrap interval.",
         "Revisit the sample size if the result is inconclusive."),
    ]):
        y = 606 + 55 * j
        text(32, y, stage, 11.5, TEAL, True)
        text(105, y, detail1, 11.2)
        text(105, y + 17, detail2, 11.2)

    for x, label in [(537, "Owner"), (662, "When"), (790, "Trigger and response")]:
        text(x, 597, label, 10.7, MUTED, True)
    line(537, 610, right)
    rules = [
        ("Shift lead", "3-packer shifts", "If late orders exceed 5%, pause the next test",
         "and check the packing queue before resuming."),
        ("Data analyst", "After each shift", "If any timestamp is missing or out of order,",
         "hold analysis until the record is reconciled."),
        ("Ops manager", "After 12 pairs", "Expand only if the 3-packer late rate averages <1%",
         "and the lower savings bound exceeds zero."),
    ]
    for j, (owner, cadence, first, second) in enumerate(rules):
        y = 628 + 47 * j
        text(537, y, owner, 11.1, INK, True)
        text(662, y, cadence, 10.9, MUTED)
        text(790, y, first, 11.05)
        text(790, y + 16, second, 11.05)
        line(537, y + 29, right)

    block(0, 772, WIDTH, HEIGHT - 772, PALE)
    text(32, 791, "Cost model", 10.4, NAVY, True)
    text(130, 791, "USD 6 per late order + USD 34.50 per overtime hour. Extra staff cost USD 184 per shift. Pre-sort costs USD 32 + USD 0.19 per order and shortens packing by 17%.", 10.3, MUTED)
    text(32, 814, "Evidence", 10.4, NAVY, True)
    text(130, 814, "Synthetic discrete-event simulation. Each policy faces the same orders within a day and load. The interval uses 4,000 paired day resamples.", 10.3, MUTED)

    # Check every rendered text box in page-point coordinates before exporting.
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    bounds = []
    for artist in labels:
        bbox = artist.get_window_extent(renderer)
        assert fig.bbox.contains(*bbox.min) and fig.bbox.contains(*bbox.max), artist.get_text()
        for previous, box in bounds:
            if bbox.overlaps(box):
                raise ValueError(f"Label collision between {previous!r} and {artist.get_text()!r}")
        bounds.append((artist.get_text(), bbox))
    fig.savefig(OUT / "a3.png", dpi=144)
    fig.savefig(OUT / "a3.pdf", metadata={"Title": "Dispatch capacity | Synthetic A3 decision report",
                                         "CreationDate": None, "ModDate": None})
    plt.close(fig)
    print(f"A3 landscape. Reconciled 576 daily records and checked {len(labels)} text boxes.")


if __name__ == "__main__":
    draw(read_results())
