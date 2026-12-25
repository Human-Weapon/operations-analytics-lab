"""Run paired dock dispatch trials. One clock tick is 15 minutes after 06:00."""
import csv
from itertools import product
from pathlib import Path
from statistics import median
from typing import NamedTuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


OUT = Path(__file__).resolve().parent / "results"
HISTORY, DAYS, END = 56, 80, 36
TYPES = ("Dry", "Chilled", "Bulky")
# Door ID, inclusive opening, exclusive closing, eligible trailer types.
DOORS = (("West", 0, 32, (0, 2)), ("East", 0, 34, (0, 1)), ("Flex", 4, END, (0, 1, 2)))
MAX_TIME = (4, 4, 5)
RATES = (4, 22, 6)
OVERFLOW = 240
RULES = ("oldest", "queue", "appointments", "queue_guard", "appointments_guard")


class Day(NamedTuple):
    kind: tuple
    booked: tuple
    arrival: tuple
    duration: tuple


def generate(day):
    rng = np.random.default_rng([19073, day])
    n = int(rng.integers(28, 37))
    kind = rng.choice(3, n, p=[.48, .30, .22])
    booked = np.rint(rng.choice([7, 17, 24], n, p=[.38, .33, .29]) +
                     rng.normal(0, 3.3, n)).clip(0, 28).astype(int)
    delay = np.rint(rng.normal(0, 1.65, n) + rng.normal(.45, .85)).clip(-3, 5).astype(int)
    arrival = np.maximum(0, booked + delay)
    duration = 1 + rng.binomial(np.array(MAX_TIME)[kind] - 1,
                               np.array([.39, .55, .64])[kind])
    return Day(*(tuple(map(int, values)) for values in (kind, booked, arrival, duration)))


def fit(history):
    # All durations and lateness are from completed days strictly before the test.
    estimates = []
    for c in range(len(TYPES)):
        sample = [(a - b, d) for h in history for k, b, a, d in zip(*h) if k == c]
        estimates.append(tuple(round(median(x)) for x in zip(*sample)))
    return tuple(estimates)


def cost(kind, wait, external):
    return RATES[kind] * wait + OVERFLOW * int(external)


def eligible(d, t, k):
    _, start, stop, kinds = DOORS[d]
    return k in kinds and start <= t and t + MAX_TIME[k] <= stop


def matchings(t, waiting, free, kinds):
    """All maximum-cardinality starts, ranked by queue seniority then door ID."""
    choices = [[None] + [j for j in waiting if eligible(d, t, kinds[j])] for d in free]
    largest, options = 0, []
    for combo in product(*choices):
        used = [j for j in combo if j is not None]
        if len(used) < largest or len(used) != len(set(used)):
            continue
        if len(used) > largest:
            largest, options = len(used), []
        plan = tuple((j, d) for j, d in zip(combo, free) if j is not None)
        options.append(plan)
    rank = {j: i for i, j in enumerate(waiting)}
    return sorted(options, key=lambda plan: (sorted(rank[j] for j, d in plan),
                                             sorted((rank[j], d) for j, d in plan)))


def rollout(t, plan, doors, jobs, kinds, typical):
    """Score one current matching using a cheap oldest-eligible continuation to closing."""
    ready = doors.copy()
    remaining = dict(jobs)
    score = 0
    for j, d in plan:
        score += cost(kinds[j], t - remaining.pop(j), False)
        ready[d] = t + typical[kinds[j]]
    # This forecast schedule is discarded immediately after comparing root actions.
    for j, eta in sorted(remaining.items(), key=lambda pair: (pair[1], pair[0])):
        best = END, -1
        for d, available in enumerate(ready):
            start = max(eta, available, t + 1, DOORS[d][1])
            if eligible(d, start, kinds[j]):
                best = min(best, (start, d))
        start, d = best
        score += cost(kinds[j], start - eta, d < 0)
        if d >= 0:
            ready[d] = start + typical[kinds[j]]
    return score


def choose(rule, t, kinds, booked, arrived, active, estimates):
    """No access to realized future check-ins, service durations or completion times."""
    waiting = sorted(arrived, key=lambda j: (arrived[j], j))
    free = [d for d in range(len(DOORS)) if d not in active]
    options = matchings(t, waiting, free, kinds)
    if rule == "oldest" or len(options) == 1:
        return options[0]
    if rule.endswith("_guard"):
        # Preserve the oldest-first set of people waiting at least an hour.
        required = {j for j, d in options[0] if t - arrived[j] >= 4}
        options = [p for p in options if required.issubset(j for j, d in p)]
    typical = [x[1] for x in estimates]
    ready = [t] * len(DOORS)
    for d, (j, start) in active.items():
        ready[d] = max(t + 1, start + typical[kinds[j]])
    jobs = dict(arrived)
    if rule.startswith("appointments"):
        for j, slot in booked.items():
            jobs[j] = max(t + 1, slot + estimates[kinds[j]][0])
    return min(options, key=lambda plan: rollout(t, plan, ready, jobs, kinds, typical))


def replay(h, rule, estimates):
    pending = dict(enumerate(h.booked))
    queue, active, ledger = {}, {}, {}
    for t in range(END):
        # Only the simulator knows when service will finish.
        active = {d: (j, s) for d, (j, s) in active.items() if s + h.duration[j] > t}
        for j in tuple(pending):
            if h.arrival[j] == t:
                queue[j] = t
                del pending[j]
        if not queue or len(active) == len(DOORS):
            continue
        visible = pending if rule.startswith("appointments") else {}
        action = choose(rule, t, h.kind, visible, queue, active, estimates)
        for j, d in action:
            del queue[j]
            active[d] = j, t
            ledger[j] = t, d
    assert not pending
    for j in queue:
        ledger[j] = END, -1
    return [ledger[j] for j in range(len(h.kind))]


def audit(h, ledger, rule):
    assert len(ledger) == len(h.kind) == len(h.arrival) == len(h.duration) == len(h.booked)
    occupied = set()
    for j, (start, d) in enumerate(ledger):
        k, length = h.kind[j], h.duration[j]
        assert 0 <= h.arrival[j] <= start <= END and 1 <= length <= MAX_TIME[k]
        if d == -1:
            assert start == END
            continue
        assert 0 <= d < len(DOORS)
        _, opening, closing, accepts = DOORS[d]
        assert k in accepts and opening <= start <= closing - MAX_TIME[k]
        for tick in range(start, start + length):
            assert (d, tick) not in occupied and tick < closing
            occupied.add((d, tick))
    # Independently reconstruct each queue. An augmenting path can move an older
    # truck to a different door while preserving its place in the served set.
    for tick in range(END):
        waiting = sorted((h.arrival[j], j) for j, (s, d) in enumerate(ledger)
                         if h.arrival[j] <= tick <= s)
        actual = {j for a, j in waiting if ledger[j][0] == tick}
        busy = {d for j, (s, d) in enumerate(ledger) if s < tick < s + h.duration[j]}
        matched = {}

        def assign(j, seen):
            for d, (_, opening, closing, types) in enumerate(DOORS):
                if d in seen or d in busy or h.kind[j] not in types:
                    continue
                if tick < opening or closing - tick < MAX_TIME[h.kind[j]]:
                    continue
                seen.add(d)
                if d not in matched or assign(matched[d], seen):
                    matched[d] = j
                    return True
            return False

        for _, j in waiting:
            assign(j, set())
        assert len(actual) == len(matched)
        if rule == "oldest":
            assert actual == set(matched.values())
        if rule.endswith("_guard"):
            assert all(j in actual for j in matched.values() if tick - h.arrival[j] >= 4)


def test_policy(h, estimates):
    assert eligible(0, 28, 0) and not eligible(0, 29, 0)
    assert not eligible(2, 3, 2) and eligible(2, 4, 2) and not eligible(0, 0, 1)
    assert matchings(0, [0, 1], [0, 1], [0, 2]) == [((1, 0), (0, 1))]
    assert matchings(0, [0, 1], [0], [0, 0])[0] == ((0, 0),)
    cutoff = 14
    for rule in RULES:
        ledger = replay(h, rule, estimates)
        # Delay unseen trucks and change service lengths for unstarted jobs.
        changed = h._replace(
            arrival=tuple(min(35, a + 2) if a > cutoff else a for a in h.arrival),
            duration=tuple(d if ledger[j][0] < cutoff else 1 + d % MAX_TIME[h.kind[j]]
                           for j, d in enumerate(h.duration)))
        revised = replay(changed, rule, estimates)
        def prefix(rows):
            return [(j, s, d) for j, (s, d) in enumerate(rows) if s <= cutoff]
        assert prefix(ledger) == prefix(revised)
    for bad in [[(0, 0), (0, 0)], [(0, 2), (1, 1)], [(29, 0), (0, 1)], [(0, 0), (END, -1)]]:
        try:
            audit(Day((0, 0), (0, 0), (0, 0), (1, 1)), bad, "oldest")
        except AssertionError:
            continue
        raise AssertionError("Infeasible schedule was accepted")
    # At tick 5 only East is free. A new chilled load is more expensive to hold,
    # but the guarded policy must preserve the dry truck's first-eligible start.
    args = (5, (0, 1, 0, 0), {}, {0: 1, 1: 5}, {0: (2, 4), 2: (3, 4)}, estimates)
    assert choose("queue_guard", *args) == ((0, 1),)
    assert choose("queue", *args) == ((1, 1),)


def write(name, header, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header.split())
        writer.writerows(rows)


def evaluate(estimates):
    ledgers, daily, totals = [], [], {}
    for rule in RULES:
        observations = []
        for day in range(HISTORY, HISTORY + DAYS):
            h = generate(day)
            records = replay(h, rule, estimates)
            audit(h, records, rule)
            rows = []
            for j, (start, d) in enumerate(records):
                k = h.kind[j]
                wait = start - h.arrival[j]
                fee = cost(k, wait, d < 0)
                rows.append((k, 15 * wait, int(d < 0), fee))
                ledgers.append((rule, day, j, TYPES[k], h.booked[j], h.arrival[j],
                                h.duration[j], DOORS[d][0] if d >= 0 else "Outside", start, fee))
            obs = np.array(rows)
            observations.append(obs)
            _, waits, outside, fees = obs.T
            assert fees.sum() == sum(wait * RATES[k] // 15 + out * OVERFLOW
                                     for k, wait, out, fee in rows)
            daily.append((rule, day, len(rows), fees.sum(), outside.sum(),
                          (waits > 60).sum(), waits.max()))
        totals[rule] = observations
    write("dispatches.csv", "policy day truck load booked_tick arrival_tick service_ticks "
          "door start_tick cost_usd", ledgers)
    write("days.csv", "policy day trucks cost_usd outside over_60_min max_wait_min", daily)
    return totals


def summarize(trials):
    summary, split, rows, comparisons = [], [], [], []
    for rule, samples in trials.items():
        k, wait, out, fee = np.concatenate(samples).T
        q95 = int(np.quantile(wait, .95, method="inverted_cdf"))
        summary.append((rule, len(wait), fee.sum() / DAYS, out.sum(), wait.mean(),
                        q95, wait.max(), (wait > 60).mean() * 100, (wait > 120).mean() * 100))
        for code, label in enumerate(TYPES):
            mask = k == code
            split.append((rule, label, mask.sum(), out[mask].sum(), wait[mask].mean(),
                          (wait[mask] > 60).sum(), (wait[mask] > 120).sum(), wait[mask].max()))
    write("summary.csv", "policy trucks mean_daily_usd outside mean_wait_min p95_min max_wait_min "
          "over_60_pct over_120_pct", summary)
    write("loads.csv", "policy load trucks outside mean_wait_min over_60 over_120 max_wait_min", split)
    # Reuse paired day multiplicities. Recalculate the ratio of counts in each draw.
    draws = 5000
    weights = np.random.default_rng(19074).multinomial(DAYS, np.full(DAYS, 1/DAYS), draws)
    n = np.array([len(x) for x in trials["oldest"]])
    bulky = np.array([(x[:, 0] == 2).sum() for x in trials["oldest"]])
    pairs = [("oldest", r) for r in RULES[1:]] + [
        ("queue", "appointments"), ("queue", "queue_guard"),
        ("appointments", "appointments_guard"), ("queue_guard", "appointments_guard")]
    for base, candidate in pairs:
        daily = []
        for before, after in zip(trials[base], trials[candidate], strict=True):
            assert np.array_equal(before[:, 0], after[:, 0])
            mask = before[:, 0] == 2
            daily.append((before[:, 3].sum() - after[:, 3].sum(),
                          (after[:, 1] > 120).sum() - (before[:, 1] > 120).sum(),
                          (after[mask, 1] > 120).sum() - (before[mask, 1] > 120).sum()))
        savings, tail, bulky_tail = np.array(daily).T
        for key, diff, denom in [("daily_savings_usd", savings, np.ones(DAYS)),
                                 ("over_120_change_pp", tail * 100, n),
                                 ("bulky_over_120_change_pp", bulky_tail * 100, bulky)]:
            est = diff.sum() / denom.sum()
            lo, hi = np.quantile((weights @ diff) / (weights @ denom), [.025, .975])
            rows.append((base, candidate, key, est, lo, hi, draws))
        comparisons.append((base, candidate, (savings < 0).sum(), (savings == 0).sum(),
                            (savings > 0).sum(), HISTORY + savings.argmin(), -savings.min()))
    write("paired.csv", "reference candidate metric estimate low_95 high_95 draws", rows)
    write("exceptions.csv", "reference candidate days_costlier days_tied days_cheaper "
          "worst_day extra_usd_worst_day", comparisons)
    return rows


def draw(rows):
    ink, gray, teal, brick, grid = "#152D42", "#536679", "#04786C", "#B64832", "#DFE6E9"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.spines.left": False, "axes.spines.bottom": False,
                         "xtick.color": gray, "ytick.color": ink, "axes.labelcolor": gray,
                         "xtick.major.size": 0, "ytick.major.size": 0})
    fig = plt.figure(figsize=(13, 6.3), facecolor="white")
    fig.text(.05, .919, "INBOUND OPERATIONS    /    SIMULATED TRUCK ARRIVALS", weight="bold", color=teal)
    fig.text(.05, .835, "Cheaper dispatch can leave bulky trucks waiting longer",
             size=20, weight="bold")
    fig.text(.05, .768, "Each rule faces the same 2,560 check-ins over 80 days. "
             "Both charts compare it with oldest-first dispatch.", color=gray, size=12)
    labels = ["Queue only", "With bookings", "Queue + guard", "Bookings + guard"]
    lookup = {(rule, metric): (point, lo, hi)
              for ref, rule, metric, point, lo, hi, draws in rows if ref == "oldest"}
    panels = [
        (.196, "daily_savings_usd", "Daily savings", "USD per day", (0, 510), range(0, 501, 100)),
        (.605, "bulky_over_120_change_pp", "Bulky trucks waiting over two hours",
         "Change in share, percentage points", (-3, 26), range(0, 26, 5)),
    ]
    for panel, (x, key, title, unit, limits, ticks) in enumerate(panels):
        ax = fig.add_axes([x, .258, .336, .389])
        ax.set_title(title, loc="left", weight="bold", size=12, color=ink, pad=13)
        ax.set_axisbelow(True)
        ax.grid(axis="x", color=grid)
        ax.axvline(0, color=gray, lw=1.1)
        for i, rule in enumerate(RULES[1:]):
            point, lo, hi = lookup[rule, key]
            color = (brick if lo > 0 else gray) if panel else teal
            ax.errorbar(point, i, xerr=[[point-lo], [hi-point]], fmt="o", color=color,
                        lw=2.3, capsize=5, ms=7)
            label = f"{point:+.2f}" if panel else f"${point:.0f}"
            ax.text(hi + (.8 if panel else 14), i, label, weight="bold", va="center", color=color)
        ax.set_yticks(range(4), labels if panel == 0 else [""] * 4)
        ax.set_xticks(ticks)
        ax.set(xlim=limits, ylim=(3.5, -.5), xlabel=unit)
    fig.text(.05, .104, "After one hour, a truck keeps priority if oldest-first would start it in the current queue.",
             weight="bold", color=ink)
    fig.text(.05, .05, "Whiskers show paired 95% bootstrap intervals from 5,000 resamples of "
             "whole days. The bulky group contains 608 trucks.", size=10, color=gray)
    fig.savefig(OUT / "decision.png", dpi=145, metadata={"Software": "Matplotlib"})
    plt.close(fig)


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    OUT.mkdir(exist_ok=True)
    estimates = fit([generate(day) for day in range(HISTORY)])
    write("estimates.csv", "load delay_ticks service_ticks",
          ((name, *pair) for name, pair in zip(TYPES, estimates)))
    test_policy(generate(HISTORY), estimates)
    draw(summarize(evaluate(estimates)))
    print((OUT / "summary.csv").read_text(encoding="utf-8"))
    print("Passed time, capacity, compatibility, cost, seniority and hidden-outcome checks.")


if __name__ == "__main__":
    main()
