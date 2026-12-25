"""Two equal review budgets with frozen order and a common dollar scale."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch


def draw(path, choices, revised):
    ink, teal, sand, muted, line = "#152D42", "#06776C", "#E8B675", "#536679", "#DEE7EB"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink,
                         "text.parse_math": False, "xtick.color": muted, "ytick.color": ink,
                         "xtick.major.size": 0, "ytick.major.size": 0})
    fig = plt.figure(figsize=(13.6, 6.7), facecolor="white")
    fig.text(.045, .924, "TRANSFER CONTROL    /    INVENTORY IN TRANSIT", color=teal, weight="bold")
    fig.text(.955, .924, "SIMULATED DATA", color=teal, ha="right", weight="bold", size=10)
    covered = {k: sum(revised.get(r[0], 0) for r in rows)/100 for k, rows in choices.items()}
    fig.text(.045, .833, f"Five reviews by value covered ${covered['value']:,.2f} still overdue",
             size=20, weight="bold")
    fig.text(.045, .766, f"Oldest first covered ${covered['age']:,.2f}. Late receipt postings "
             "cleared the entire overdue balance of T031.", size=12, color=muted)
    fig.legend(handles=[Patch(color=teal, label="Still overdue"), Patch(color=sand, label="Cleared by late postings")],
               loc="center left", bbox_to_anchor=(.035, .685), ncol=2, frameon=False)
    for left, key, title in [(.095, "value", "Largest overdue value first"),
                              (.585, "age", "Most hours past due first")]:
        ax = fig.add_axes([left, .205, .285, .342])
        rows = choices[key]
        refs = [r[0] for r in rows]
        still = [revised.get(ref, 0)/100 for ref in refs]
        remaining = [row[-1]/100 - n for row, n in zip(rows, still)]
        ax.set_axisbelow(True)
        ax.grid(axis="x", color=line)
        ax.spines[:].set_visible(False)
        ax.set_xlim(0, 6000)
        ax.set_ylim(4.6, -.6)
        ax.barh(range(5), still, height=.59, color=teal)
        ax.barh(range(5), remaining, left=still, height=.59, color=sand)
        ax.set_yticks(range(5), refs)
        ax.set_xticks([0, 2000, 4000, 6000], ["$0", "$2k", "$4k", "$6k"])
        ax.text(-.17, 1.085, title, transform=ax.transAxes, weight="bold", size=12)
        ax.text(1.285, 1.085, "Still overdue", ha="right", transform=ax.transAxes,
                weight="bold", size=10, color=teal)
        for j, n in enumerate(still):
            ax.text(1.285, j, f"${n:,.2f}", transform=ax.get_yaxis_transform(),
                    ha="right", va="center", weight="bold", size=10)
    fig.text(.045, .085, "Each bar shows the overdue value at hour 312. The two lists stay fixed "
             "while receipts posted through hour 384 update that balance.", size=10.5, color=muted)
    fig.savefig(path, dpi=145, metadata={"Software": "Matplotlib"})
    plt.close(fig)
