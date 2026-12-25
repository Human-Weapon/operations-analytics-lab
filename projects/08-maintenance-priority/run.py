"""Paired backlog experiments for a fictional maintenance service."""
from collections import Counter, defaultdict
import csv
from dataclasses import astuple, dataclass
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent / "results"
HORIZON = 42
SEED = 8100
REPEATS = 80
STARVATION_AGE = 15
SCENARIOS = {"Reduced": (15, 12), "Regular": (18, 14), "Expanded": (21, 16)}
SKILLS = ("Mechanical", "Electrical")
POLICIES = ("Oldest first", "Risk and age")
METRICS = ("critical_days", "downtime_hours", "overdue_days", "aged_routine_days",
           "completed", "open_at_end", "max_routine_wait")


@dataclass(frozen=True)
class Order:
    code: str
    arrival: int
    skill: str
    hours: int
    priority: str
    outage: bool
    target_days: int


def save(name, header, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def generate(seed):
    """A new independent asset per order, including a pre-existing opening backlog."""
    rng = np.random.default_rng(seed)
    arrivals = list(rng.integers(-12, 0, size=64))
    for day in range(HORIZON):
        rate = 8.6 if 14 <= day < 21 else 6.9
        arrivals.extend([day] * rng.poisson(rate))
    orders = []
    for i, day in enumerate(sorted(arrivals)):
        priority = rng.choice(["Critical", "High", "Routine"], p=[.14, .29, .57])
        probability = {"Critical": .85, "High": .55, "Routine": .08}[priority]
        target = {"Critical": 1, "High": 4, "Routine": 10}[priority]
        skill = "Mechanical" if rng.random() < .56 else "Electrical"
        orders.append(Order(f"J{i:04}", int(day), skill, int(rng.integers(2, 7)),
                            str(priority), bool(rng.random() < probability), target))
    return orders


def ranking(order, day, policy):
    if policy == "Oldest first":
        return (order.arrival, order.code)
    age = day - order.arrival
    severity = {"Critical": 20, "High": 8, "Routine": 0}[order.priority]
    score = severity + 9 * order.outage + 1.2 * age + max(0, age - order.target_days)
    # A 15-day-old job enters a strict oldest-first queue, subject to capacity.
    if age >= STARVATION_AGE:
        return (0, order.arrival, order.code)
    return (1, -score, order.arrival, order.code)


def dispatch(orders, caps, policy):
    arrivals = defaultdict(list)
    for order in orders:
        arrivals[max(0, order.arrival)].append(order)
    pending = []
    completed = {}
    history = []
    for day in range(HORIZON):
        pending.extend(arrivals[day])
        opening = len(pending)
        available = dict(zip(SKILLS, caps))
        remaining = []
        for order in sorted(pending, key=lambda row: ranking(row, day, policy)):
            if order.hours <= available[order.skill]:
                available[order.skill] -= order.hours
                completed[order.code] = day
            else:
                remaining.append(order)
        pending = remaining
        # Exposure is measured at day-end after that day's completions.
        critical = sum(o.priority == "Critical" for o in pending)
        outage = 24 * sum(o.outage for o in pending)
        overdue = sum(day - o.arrival + 1 >= o.target_days for o in pending)
        aged = sum(o.priority == "Routine" and day - o.arrival + 1 >= STARVATION_AGE
                   for o in pending)
        history.append([day, opening, opening - len(pending), len(pending), critical,
                        outage, overdue, aged, *[cap - available[s] for s, cap in zip(SKILLS, caps)]])
    data = np.array(history)
    max_wait = max((completed.get(o.code, HORIZON - 1) - o.arrival + 1
                    for o in orders if o.priority == "Routine"), default=0)
    scores = [*data[:, 4:8].sum(axis=0), len(completed), len(pending), max_wait]
    audit(orders, caps, completed, data)
    return np.array(scores), completed, history


def audit(orders, caps, completed, history):
    """Recompute exposure from completion stamps, independent of queue aggregation."""
    by_day_skill = Counter()
    expected = np.zeros(4, dtype=int)
    for order in orders:
        start = max(order.arrival, 0)
        stop = completed.get(order.code, HORIZON)
        if stop < HORIZON:
            assert stop >= start
            by_day_skill[stop, order.skill] += order.hours
        days = stop - start
        expected[0] += days * (order.priority == "Critical")
        expected[1] += days * 24 * order.outage
        expected[2] += max(0, stop - max(0, order.arrival + order.target_days - 1))
        if order.priority == "Routine":
            expected[3] += max(0, stop - max(0, order.arrival + STARVATION_AGE - 1))
    assert np.array_equal(expected, history[:, 4:8].sum(axis=0))
    assert len(completed) + history[-1, 3] == len(orders)
    assert history[:, 2].sum() == len(completed)
    for j, (skill, capacity) in enumerate(zip(SKILLS, caps)):
        used = [by_day_skill[d, skill] for d in range(HORIZON)]
        assert np.array_equal(used, history[:, 8 + j]) and max(used) <= capacity


def summarize(sample, seed):
    """Bootstrap the mean of paired changes by resampling complete demand paths."""
    rng = np.random.default_rng(seed)
    change = sample[:, 1] - sample[:, 0]
    draws = rng.integers(0, len(change), size=(2000, len(change)))
    lower, upper = np.quantile(change[draws].mean(axis=1), [.025, .975], axis=0)
    return np.column_stack((sample.mean(axis=0).T, change.mean(axis=0), lower, upper))


def chart(summary):
    fig, axes = plt.subplots(1, 3, figsize=(13.3, 5.1))
    fig.subplots_adjust(left=.095, right=.96, top=.70, bottom=.25, wspace=.31)
    fig.text(.034, .904, "Which orders wait when capacity is tight?", color="#112e43", size=20, weight="bold")
    fig.text(.035, .815, "80 paired, 42-day simulations   /   fictional orders   /   lower exposure is better", size=11, color="#465f71")
    for ax, metric, title in zip(axes, (0, 1, 3), ("Critical order-days", "Downtime proxy, hours", "Aged routine order-days")):
        for policy, label, color in [(0, POLICIES[0], "#7893ab"), (1, POLICIES[1], "#087d70")]:
            values = [summary[name][metric, policy] for name in SCENARIOS]
            bars = ax.barh(np.arange(3) + (policy - .5) * .32, values, height=.26, color=color, label=label)
            ax.bar_label(bars, labels=[f"{v:,.0f}" for v in values], padding=4, color="#213e54", size=9)
        limit = max(s[metric, :2].max() for s in summary.values())
        ax.set_xlim(0, 1.34 * limit)
        ax.set_title(title, loc="left", weight="bold", size=12, pad=10)
        ax.set_yticks(np.arange(3), list(SCENARIOS) if ax is axes[0] else [""] * 3)
        ax.set_ylim(2.5, -.5)
        ax.set_xticks([])
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, labelcolor="#354f62")
    axes[0].legend(loc="upper left", bbox_to_anchor=(-.05, -.06), ncol=2, frameon=False)
    fig.text(.476, .14, "Capacity varies by trade. Routine orders count as aged at 15 days.", size=10, color="#465f71")
    fig.savefig(OUT / "exposure.png", dpi=150)
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    samples = {name: [] for name in SCENARIOS}
    single_day, single_plan = [], []
    for seed in range(SEED, SEED + REPEATS):
        orders = generate(seed)
        for name, caps in SCENARIOS.items():
            pair = []
            for policy in POLICIES:
                scores, closed, history = dispatch(orders, caps, policy)
                pair.append(scores)
                if name == "Regular" and seed == SEED:
                    single_day.extend([[policy, *row] for row in history])
                    single_plan.extend([[policy, *astuple(o), closed.get(o.code, "open")] for o in orders])
            samples[name].append(pair)
    summary = {name: summarize(np.array(pairs), SEED + i) for i, (name, pairs) in enumerate(samples.items())}
    display = []
    for name, values in summary.items():
        for metric, result in zip(METRICS, values):
            display.append([name, metric, *np.round(result, 3)])
    save("comparison.csv", ["capacity", "measure", "oldest_first", "risk_age", "paired_change",
                            "mean_change_ci025", "mean_change_ci975"], display)
    save("example_orders.csv", ["policy", "order", "arrival_day", "skill", "hours", "priority",
                                "outage", "target_days", "completion_day"], single_plan)
    save("example_days.csv", ["policy", "day", "opening", "completed", "closing", *METRICS[:4],
                              "mechanical_hours", "electrical_hours"], single_day)
    save("replications.csv", ["capacity", "seed", "policy", *METRICS],
         ([name, SEED + i, policy, *values] for name, runs in samples.items()
          for i, pair in enumerate(runs) for policy, values in zip(POLICIES, pair)))
    chart(summary)
    print(f"Audited {len(SCENARIOS) * REPEATS * len(POLICIES)} schedules.")
    for row in display:
        if row[0] == "Regular":
            print(", ".join(map(str, row)))


if __name__ == "__main__":
    main()
