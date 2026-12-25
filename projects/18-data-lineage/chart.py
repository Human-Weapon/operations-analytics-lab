"""Render every publication check, including retries, from the replay ledger."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from fixtures import CHECKS, HOURS
from warehouse import TILES


def draw(path, ledger, summary):
    ink, teal, muted = "#152D42", "#04786C", "#536679"
    fresh, stale, detail = "#B8E1D8", "#E09A55", "#794420"
    baseline, selective = summary
    flags = {(p, t, h, m): h == served for h, m, p, t, _, served, _, _ in ledger}
    labels = ["Completed picks", "Units shipped", "Slow picks", "Shipment value",
              "Fragile units", "Picking minutes", "Units per hour"]
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink})
    fig = plt.figure(figsize=(13.4, 7.4), facecolor="white")

    def text(x, y, label, size=11, color=ink, bold=False, align="left"):
        fig.text(x, y, label, ha=align, va="center", fontsize=size, color=color,
                 weight="bold" if bold else "normal")

    def box(x, y, w, h, current):
        fig.add_artist(Rectangle((x, y - h / 2), w, h, linewidth=0,
                                 facecolor=fresh if current else stale))
        if not current:
            fig.add_artist(Rectangle((x + w * 0.22, y - 0.0018), w * 0.56, 0.0036,
                                     linewidth=0, facecolor=detail))

    text(.042, .935, "WAREHOUSE DATA    /    RELEASE CONTROLS", 11, teal, True)
    text(.958, .935, "SIMULATED DATA", 10, teal, True, "right")
    text(.042, .856, f"Column lineage avoided {baseline[4]} unnecessary holds", 20, bold=True)
    text(.042, .792, f"Current readings rose from {baseline[2]} to {selective[2]} out of "
         f"{selective[1]} checks. Neither policy published an affected KPI as current.", 12, muted)
    text(.042, .701, "Hour ending", 11, bold=True)
    text(.958, .701, "Current", 11, bold=True, align="right")
    start, step = .206, .057
    for i, hour in enumerate(HOURS):
        text(start + step * (i + .5), .701, f"{hour:02}:00", 10, muted, align="center")

    def row(y, name, policy, tile):
        text(.042, y, name, 11, bold=policy == "blanket")
        count = 0
        for i, hour in enumerate(HOURS):
            for j, minute in enumerate(CHECKS):
                ok = flags[policy, tile, hour, minute]
                count += ok
                x = start + i * step + .0025 + j * .0133
                box(x, y, .0121, .040, ok)
        text(.958, y, f"{count} / 48", 11, bold=True, align="right")

    row(.642, "Blanket hold¹", "blanket", next(iter(TILES)))
    text(.042, .565, "COLUMN LINEAGE", 10, teal, True)
    box(.665, .565, .0121, .021, True)
    text(.685, .565, "Current hour", 10, muted)
    box(.815, .565, .0121, .021, False)
    text(.835, .565, "Previous hour", 10, muted)
    for i, (tile, name) in enumerate(zip(TILES, labels, strict=True)):
        row(.505 - i * .052, name, "lineage", tile)
    text(.042, .104, "Each hour has four checks, left to right at +10, +25, +40 and +55 minutes.",
         11, bold=True)
    text(.042, .053, "¹ All seven KPIs followed this same schedule under the blanket policy. "
         "A held reading keeps its original timestamp.", 10, muted)
    fig.savefig(path, dpi=150, metadata={"Software": "Matplotlib"})
    plt.close(fig)
