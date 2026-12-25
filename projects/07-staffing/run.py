"""A deterministic seven-day warehouse roster with a CP-SAT solver and an independent audit."""
import csv
from collections import Counter
from itertools import product
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from ortools.sat.python import cp_model

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
SHIFTS = ("Early", "Late")
ROLES = ("Receive", "Pick", "Dispatch")
AGENCY_COST = 365  # All-in price of one eight-hour shift.
SCENARIOS = ("Regular", "Absences", "Surge + absences")
# Worker code, hourly wage, eligible roles. Every ID is invented.
STAFF = {
    "W01": (25, ("Receive", "Pick", "Dispatch")),
    "W02": (25, ("Receive", "Pick", "Dispatch")),
    "W03": (24, ("Receive", "Dispatch")),
    "W04": (24, ("Receive", "Dispatch")),
    "W05": (23, ("Receive", "Pick")),
    "W06": (23, ("Receive", "Pick")),
    "W07": (23, ("Pick", "Dispatch")),
    "W08": (23, ("Pick", "Dispatch")),
    "W09": (22, ("Receive",)),
    "W10": (22, ("Dispatch",)),
    "W11": (21, ("Pick",)),
    "W12": (21, ("Pick",)),
    "W13": (21, ("Pick",)),
    "W14": (21, ("Pick",)),
    "W15": (21, ("Pick",)),
}
PLAN = [
    # Required posts in the early shift and late shift, following ROLES order.
    ((2, 3, 1), (1, 3, 2)),
    ((2, 3, 1), (1, 2, 2)),
    ((2, 3, 1), (1, 3, 2)),
    ((2, 3, 1), (1, 3, 2)),
    ((2, 3, 1), (1, 3, 2)),
    ((1, 3, 1), (1, 2, 1)),
    ((1, 2, 1), (1, 2, 1)),
]


def save(name, header, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def scenario(name):
    absent = {("W02", 6), ("W06", 0), ("W12", 4), ("W14", 5)}
    if name != "Regular":
        absent |= set(product(("W01", "W08", "W10"), (2, 3, 4)))
    demand = {}
    for d, s, j in product(range(7), range(2), range(3)):
        extra = name == "Surge + absences" and 2 <= d <= 4 and j == 1
        demand[d, s, ROLES[j]] = PLAN[d][s][j] + int(extra)
    return demand, absent


def dispatch_board(demand, absent):
    """A rolling manual rule. Fill each post with the least scheduled eligible worker."""
    roster = []
    load = Counter()
    used = set()
    late = set()
    for (day, shift, role), needed in demand.items():
        for _ in range(needed):
            eligible = [w for w, (_, roles) in STAFF.items()
                        if role in roles and load[w] < 6
                        and (w, day) not in absent | used
                        and not (shift == 0 and (w, day - 1) in late)]
            if eligible:
                worker = min(eligible, key=lambda w: (load[w], STAFF[w][0], w))
                used.add((worker, day))
                load[worker] += 1
                if shift == 1:
                    late.add((worker, day))
            else:
                worker = "Agency"
            roster.append((worker, day, shift, role))
    return roster


def optimize(demand, absent):
    model = cp_model.CpModel()
    assigned = {}
    borrowed = {}
    expenses = []
    for (day, shift, role), needed in demand.items():
        key = f"{day}_{shift}_{role}"
        posts = []
        for w, (rate, skills) in STAFF.items():
            if role in skills and (w, day) not in absent:
                decision = model.new_bool_var(f"{w}_{key}")
                assigned[w, day, shift, role] = decision
                posts.append(decision)
                expenses.append(rate * 8 * decision)
        borrowed[day, shift, role] = model.new_int_var(0, needed, f"agency_{key}")
        model.add(sum(posts) + borrowed[day, shift, role] == needed)
        expenses.append(AGENCY_COST * borrowed[day, shift, role])

    for w, (rate, _) in STAFF.items():
        working = {(d, s): sum(assigned.get((w, d, s, role), 0) for role in ROLES)
                   for d, s in product(range(7), range(2))}
        for day in range(7):
            model.add(working[day, 0] + working[day, 1] <= 1)
            if day > 0:
                model.add(working[day - 1, 1] + working[day, 0] <= 1)
        total = sum(working.values())
        overtime = model.new_bool_var(f"premium_{w}")
        model.add(total <= 5 + overtime)
        model.add(total >= 6 * overtime)
        expenses.append(rate * 4 * overtime)

    model.minimize(sum(expenses))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 77
    # Use the linear relaxation of pay, coverage and overtime for stronger bounds.
    solver.parameters.linearization_level = 2
    solver.parameters.max_deterministic_time = 2
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(solver.status_name(status))
    roster = [key for key, flag in assigned.items() if solver.value(flag)]
    for key, count in borrowed.items():
        roster.extend([("Agency", *key)] * solver.value(count))
    return roster, solver.status_name(status), solver.objective_value, solver.best_objective_bound


def audit(roster, demand, absent):
    """Rebuild every coverage requirement, rest gap and payroll line from the roster."""
    assert Counter(row[1:] for row in roster) == demand
    bill = overtime_hours = agency_shifts = 0
    starts = {w: [] for w in STAFF}
    for worker, d, s, role in roster:
        if worker == "Agency":
            agency_shifts += 1
            bill += AGENCY_COST
            continue
        assert role in STAFF[worker][1] and (worker, d) not in absent
        starts[worker].append(d * 24 + 6 + 8 * s)
    for w, times in starts.items():
        times.sort()
        assert len(times) <= 6
        assert len({t // 24 for t in times}) == len(times)
        assert all(b - a - 8 >= 12 for a, b in zip(times, times[1:]))
        hours = 8 * len(times)
        overtime = max(0, hours - 40)
        overtime_hours += overtime
        bill += (hours + overtime / 2) * STAFF[w][0]
    return int(bill), overtime_hours, agency_shifts


def chart(rows):
    fig, (cost, cover) = plt.subplots(1, 2, figsize=(12, 5.2), gridspec_kw={"width_ratios": [1.5, 1]})
    fig.subplots_adjust(left=.18, bottom=.24, right=.965, top=.73, wspace=.21)
    fig.text(.037, .905, "Scheduling for a week of uneven demand", weight="bold", size=20, color="#112e43")
    fig.text(.038, .828, "All posts covered  /  seven days  /  fictional 15-person team  /  eight-hour shifts", size=11, color="#465f71")
    for ax, column, title in [(cost, 3, "Weekly cost, USD"), (cover, 5, "Agency shifts")]:
        for j, (label, color) in enumerate(zip(["Manual rule", "CP-SAT"], ["#8094a9", "#087d70"])):
            heights = np.arange(3) + (j - .5) * .32
            values = [row[column] for row in rows[j::2]]
            bars = ax.barh(heights, values, color=color, height=.27, label=label)
            ax.bar_label(bars, labels=[f"{v:,}" for v in values], padding=5, size=10, color="#203c55")
        ax.set_xlim(0, 1.24 * max(1, max(row[column] for row in rows)))
        ax.set_ylim(2.5, -.5)
        ax.set_title(title, loc="left", weight="bold", pad=12)
        ax.set_yticks(np.arange(3), SCENARIOS if ax is cost else [""] * 3)
        if ax is cover:
            ax.xaxis.get_major_locator().set_params(integer=True)
        ax.spines[:].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#ebeff3")
        ax.tick_params(length=0, labelcolor="#354f62")
    cost.legend(loc="upper left", frameon=False, bbox_to_anchor=(-.025, -.15), ncol=2)
    fig.savefig(OUT / "rosters.png", dpi=150)
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    rows, schedules, needs, absences = [], [], [], []
    save("skills.csv", ["staff_code", "hourly_usd", "roles"],
         ((worker, rate, "|".join(roles)) for worker, (rate, roles) in STAFF.items()))
    for case in SCENARIOS:
        demand, absent = scenario(case)
        needs.extend((case, DAYS[d], SHIFTS[s], r, n) for (d, s, r), n in demand.items())
        absences.extend((case, w, DAYS[d]) for w, d in sorted(absent))
        manual = dispatch_board(demand, absent)
        roster, status, objective, bound = optimize(demand, absent)
        for name, plan in [("Manual", manual), ("CP-SAT", roster)]:
            cost, hours, borrowed = audit(plan, demand, absent)
            row = [case, name, len(plan), cost, hours, borrowed]
            if name == "CP-SAT":
                assert abs(cost - objective) < .01 and cost <= rows[-1][3]
                row.extend([status, round(bound, 2), round(100 * (cost - bound) / cost, 4)])
            else:
                row.extend(["Heuristic", "", ""])
            rows.append(row)
            print(row)
            for w, d, s, role in sorted(plan, key=lambda x: (x[1:], x[0])):
                schedules.append([case, name, DAYS[d], SHIFTS[s], role, w])
    save("coverage.csv", ["case", "day", "shift", "role", "required"], needs)
    save("unavailable.csv", ["case", "staff_code", "day"], absences)
    save("comparison.csv", ["case", "method", "posts", "cost_usd", "overtime_hours",
                            "agency_shifts", "status", "bound_usd", "relative_gap_pct"], rows)
    save("roster.csv", ["case", "method", "day", "shift", "role", "staff_code"], schedules)
    chart(rows)


if __name__ == "__main__":
    main()
