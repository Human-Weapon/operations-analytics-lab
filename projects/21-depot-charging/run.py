"""A two-observation dispatch problem nested in a monthly peak-demand Bellman equation."""
import csv
from itertools import product
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


OUT = Path(__file__).resolve().parent / "results"
NIGHTS, MONTHS = 20, 96
LEVELS = range(3, 10)  # building peak so far, in 25 kW units
BASE = (2, 1, 0, 1)
CAP = tuple(min(8, 9 - b) for b in BASE)
ENERGY = (2025, 1500, 675, 825)  # cents per indivisible 75 kWh charge
DEMAND, RESCUE = 35000, 12500  # cents per new 25 kW of peak, per substitute truck
EARLY = (8, 12)
WEIGHTS = (.58, .42)
# count, first available block (0 = 17:00, 1 = 20:00, 2 = 23:00)
LATE = ((3, 1), (7, 1), (9, 2), (12, 1), (15, 2))
LAW = ((.30, .38, .18, .12, .02), (.09, .25, .28, .30, .08))
RULES = ("immediate", "energy", "one_night", "monthly", "all_ready")


def save(name, fields, records):
    with (OUT / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields.split())
        w.writerows(records)


def schedule(e, s, slots):
    n, arrival = LATE[s]
    for h, qty in enumerate(slots):
        if qty < 0 or qty > CAP[h] or sum(slots[:h+1]) > e + n * (h >= arrival):
            return None
    missed = e + n - sum(slots)
    peak = max(x + b for x, b in zip(slots, BASE))
    variable = sum(x * c for x, c in zip(slots, ENERGY)) + RESCUE * missed
    return variable, peak, missed, slots


def catalog():
    # Preserve every feasible first action and exact peak, keeping cheapest recourse.
    actions, immediate = {}, {}
    for e, s in product(EARLY, range(len(LATE))):
        buckets = {}
        for slots in product(*(range(n + 1) for n in CAP)):
            plan = schedule(e, s, slots)
            if plan is None:
                continue
            key = slots[0], plan[1]
            buckets[key] = min(plan, buckets.get(key, plan))
        for x in range(CAP[0]+1):
            actions[e, s, x] = [p for (a, j), p in buckets.items() if a == x]
            assert actions[e, s, x]
        n, arrival = LATE[s]
        early_fill = []
        for h, capacity in enumerate(CAP):
            early_fill.append(min(capacity, e + n * (h >= arrival) - sum(early_fill)))
        immediate[e, s] = schedule(e, s, tuple(early_fill))
    return actions, immediate


def bellman(actions, horizon, tariff, all_ready=False):
    future = {p: 0.0 for p in LEVELS}
    controls = {}
    for days in range(1, horizon+1):
        values = {}
        for p in LEVELS:
            total = 0
            def evaluate(plan):
                c, peak, _, _ = plan
                return c + tariff * max(0, peak-p) + future[max(peak, p)]
            for e, weight, probs in zip(EARLY, WEIGHTS, LAW):
                trials = []
                for x in range(CAP[0]+1):
                    choices = [[a for a in actions[e, s, x] if not all_ready or a[2] == 0]
                               for s in range(len(LATE))]
                    if not all(choices):
                        continue
                    moves = [min(plans, key=lambda a: (round(evaluate(a), 6), a)) for plans in choices]
                    cost = sum(q * evaluate(a) for q, a in zip(probs, moves))
                    trials.append((round(cost, 6), x, moves))
                best, x, plans = min(trials)
                # A single action is selected before any late manifest is revealed.
                assert {a[-1][0] for a in plans} == {x}
                controls[days, p, e] = plans
                total += weight * best
            values[p] = total
        future = values
    return controls, future[3]


def inspect(e, s, plan, old):
    variable, high, backup, slots = plan
    available = e
    paid = 0
    observed = []
    for h, amount in enumerate(slots):
        if h == LATE[s][1]:
            available += LATE[s][0]
        assert 0 <= amount <= min(8, available)
        available -= amount
        observed.append(BASE[h] + amount)
        paid += amount * (27, 20, 9, 11)[h] * 75
    assert max(observed) == high <= 9
    assert available == backup and variable == paid + backup * RESCUE
    return max(old, high)


def scenario_months():
    rng = np.random.default_rng(21091)
    months = []
    for _ in range(MONTHS):
        outcomes = []
        for day in range(NIGHTS):
            i = int(rng.choice(len(EARLY), p=WEIGHTS))
            outcomes.append((EARLY[i], int(rng.choice(len(LATE), p=LAW[i]))))
        months.append(outcomes)
    return months


def oracle(actions):
    # With full foresight, fix a monthly cap, then minimize each night independently.
    return {(e, s, cap): min(a[0] for x in range(CAP[0]+1) for a in actions[e, s, x]
                              if a[1] <= cap)
            for e, s, cap in product(EARLY, range(len(LATE)), LEVELS)}


def replay(actions, immediate, controls):
    ledger, results = [], []
    bounds = oracle(actions)
    for m, path in enumerate(scenario_months()):
        perfect = min((cap-3)*DEMAND + sum(bounds[e, s, cap] for e, s in path) for cap in LEVELS)
        for rule in RULES:
            peak, fees, energy, reserve, count = 3, 0, 0, 0, 0
            for d, (e, s) in enumerate(path):
                if rule == "immediate":
                    plan = immediate[e, s]
                else:
                    left = NIGHTS - d if rule in ("monthly", "all_ready") else 1
                    plan = controls[rule][left, peak, e][s]
                after = inspect(e, s, plan, peak)
                variable, high, backup, slots = plan
                fees += DEMAND * (after - peak)
                energy += variable - RESCUE * backup
                reserve += backup
                count += e + LATE[s][0]
                ledger.append((rule, m, d, e, s, 25*peak, *slots, 25*after, backup, variable,
                               DEMAND * (after-peak)))
                peak = after
            assert fees == (peak-3) * DEMAND
            bill = energy + fees + reserve * RESCUE
            assert perfect <= bill
            results.append((rule, m, count, energy, fees, reserve, bill, perfect, 25*peak))
    save("replay.csv", "policy month night early manifest opening_peak_kw n17 n20 n23 n02 "
         "closing_peak_kw substitutes direct_cents new_peak_cents", ledger)
    save("bills.csv", "policy month trucks energy_cents demand_cents substitutes "
         "total_cents foresight_bound_cents peak_kw", results)
    return {r: np.array([row[2:] for row in results if row[0] == r]) for r in RULES}


def forward(controls):
    # Evaluate the frozen policy by propagating the full peak distribution forward.
    mass = {3: 1.0}
    cost = 0
    for d in range(NIGHTS, 0, -1):
        nxt = {p: 0.0 for p in LEVELS}
        for p, probability in mass.items():
            for e, w, law in zip(EARLY, WEIGHTS, LAW):
                for s, q in enumerate(law):
                    a = controls[d, p, e][s]
                    nxt[max(a[1], p)] += probability*w*q
                    cost += probability*w*q*a[0]
        assert abs(sum(nxt.values()) - 1) < 1e-10
        mass = nxt
    return cost + sum((p-3)*DEMAND*q for p, q in mass.items())


def report(data):
    sample = np.random.default_rng(21092).integers(MONTHS, size=(5000, MONTHS))
    rows = []
    for r, values in data.items():
        trucks, energy, fees, missed, bills, bound, peak = values.T
        advantage = (data["energy"][:, 4] - bills) / 100
        lo, hi = np.quantile(advantage[sample].mean(axis=1), [.025, .975])
        rows.append((r, round(energy.mean()/100, 2), round(fees.mean()/100, 2),
                     round(missed.mean()*RESCUE/100, 2), round(bills.mean()/100, 2),
                     trucks.sum(), missed.sum(), round(peak.mean(), 2), round(bound.mean()/100, 2),
                     round(advantage.mean(), 2), round(lo, 2), round(hi, 2), (advantage < 0).sum()))
    save("summary.csv", "policy energy_usd demand_usd substitutes_usd total_usd trucks substitutes "
         "mean_peak_kw lower_bound_usd savings_vs_energy_usd low_95 high_95 costlier_months", rows)
    return rows


def draw(rows):
    ink, blue, teal, rust, gray = "#152D42", "#366F9F", "#04786C", "#B64832", "#536679"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink})
    fig = plt.figure(figsize=(13, 6.3), facecolor="white")
    fig.text(.05, .92, "FLEET ELECTRIFICATION    /    96 SIMULATED BILLING MONTHS", color=teal, weight="bold")
    fig.text(.05, .83, "A one-night plan buys too many substitute trucks", size=21, weight="bold")
    fig.text(.05, .76, "Average monthly cost in USD", color=gray, size=12)
    for i, (c, label) in enumerate([(blue, "Energy"), (teal, "Peak charge"), (rust, "Substitutes")]):
        fig.text(.44+.126*i, .76, "■  " + label, color=c, weight="bold")
    ax = fig.add_axes([.05, .195, .90, .495])
    ax.axis("off")
    ax.set(xlim=(-2650, 10500), ylim=(4.55, -.6))
    labels = ["Charge on arrival", "Energy only", "One night", "Monthly", "Monthly, all ready"]
    for i, (label, row) in enumerate(zip(labels, rows)):
        ax.text(-2650, i, label, weight="bold" if i==4 else "normal", va="center")
        cursor = 0
        for value, c in zip(row[1:4], (blue, teal, rust)):
            ax.barh(i, value, left=cursor, color=c, height=.55)
            if value > 950:
                ax.text(cursor + value/2, i, f"${value:,.0f}", color="white", ha="center", va="center",
                        size=10, weight="bold")
            cursor += value
        ax.text(cursor+165, i, f"${row[4]:,.0f}", weight="bold", va="center")
        ax.text(10400, i, f"{row[6]:,}", color=rust if row[6] else gray,
                ha="right", va="center", weight="bold")
    fig.text(.94, .697, "Substitutes used", ha="right", color=gray, weight="bold", size=10)
    fig.text(.05, .08, f"Counts cover all {rows[0][5]:,} scheduled trucks. "
             "The monthly charge applies only to peak demand above the initial 75 kW.", color=gray, size=10)
    fig.savefig(OUT/"decision.png", dpi=140, metadata={"Software": "Matplotlib"})
    plt.close(fig)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    OUT.mkdir(exist_ok=True)
    save("manifests.csv", "early early_probability manifest late first_block conditional_probability",
         ((e, w, s, n, h, law[s]) for e, w, law in zip(EARLY, WEIGHTS, LAW)
          for s, (n, h) in enumerate(LATE)))
    assert all(abs(sum(row)-1) < 1e-12 for row in (*LAW, WEIGHTS))
    actions, immediate = catalog()
    monthly, expected = bellman(actions, NIGHTS, DEMAND)
    ready, protected = bellman(actions, NIGHTS, DEMAND, all_ready=True)
    assert expected <= protected
    assert abs(forward(monthly)-expected) < .001 and abs(forward(ready)-protected) < .001
    assert all(a[2] == 0 for plans in ready.values() for a in plans)
    assert schedule(8, 2, (7, 2, 0, 0)) is None  # A truck has not returned.
    assert schedule(8, 0, (8, 0, 0, 0)) is None  # Site limit at 17:00.
    energy, _ = bellman(actions, 1, 0)
    # The one-night decision is the last stage of the monthly policy.
    data = replay(actions, immediate, {"energy": energy, "monthly": monthly, "one_night": monthly,
                                       "all_ready": ready})
    save("policy.csv", "policy nights_left opening_peak_kw early trucks_charged_17",
         ((rule, d, p*25, e, moves[0][-1][0]) for rule, decisions in [("monthly", monthly),
          ("all_ready", ready)] for (d, p, e), moves in decisions.items()))
    draw(report(data))
    print((OUT/"summary.csv").read_text(encoding="utf-8"))
    print("Expected bills, monthly and all ready:", expected/100, protected/100)


if __name__ == "__main__":
    main()
