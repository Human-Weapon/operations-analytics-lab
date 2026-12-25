"""Calculate a changing SLA clock and reconcile it against an independent minute grid."""
import random
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent / "results"
OUT.mkdir(exist_ok=True)
HOLIDAYS = {date(2025, 1, 6), date(2025, 2, 12)}
BUDGET = {"P1": 240, "P2": 480, "P3": 1440}
ISSUES = ["Access", "Connectivity", "Sync errors", "Payments", "Device setup"]


def business_minutes(start, end):
    day = start.date()
    minutes = 0
    while day <= end.date():
        if day.weekday() < 5 and day not in HOLIDAYS:
            left = max(start, datetime.combine(day, time(8)))
            right = min(end, datetime.combine(day, time(17)))
            minutes += max(0, int((right - left).total_seconds() / 60))
        day += timedelta(days=1)
    return minutes


def generate():
    rng = random.Random(263)
    origin = datetime(2025, 1, 1)
    for i in range(1800):
        opened = origin + timedelta(minutes=rng.randrange(60 * 1440))
        issue = rng.choices(ISSUES, [0.32, 0.24, 0.14, 0.19, 0.11])[0]
        priority = rng.choices(list(BUDGET), [0.12, 0.5, 0.38])[0]
        team = rng.choice(["North", "Central", "West"])
        multiplier = [0.6, 1.3, 2.1, 1.1, 0.85][ISSUES.index(issue)]
        elapsed = int(rng.lognormvariate(7.25, 0.83) * multiplier)
        resolved = opened + timedelta(minutes=elapsed)
        events = [(opened, "Open", priority)]
        if priority != "P1" and rng.random() < 0.22:
            priority = "P2" if priority == "P3" else "P1"
            events.append((opened + timedelta(minutes=elapsed // 2), "Escalate", priority))
        events.append((resolved, "Resolve", priority))
        if rng.random() < 0.16:
            reopened = resolved + timedelta(minutes=rng.randint(15, 2880))
            events.append((reopened, "Reopen", priority))
            events.append((reopened + timedelta(minutes=rng.randint(20, 1800)), "Resolve", priority))
        yield i + 1, team, issue, events


def score(events):
    by_priority = defaultdict(int)
    for (start, status, priority), (end, _, _) in zip(events, events[1:]):
        assert start < end
        if status != "Resolve":
            by_priority[priority] += business_minutes(start, end)
    # All targets divide 1440. Integers keep exactly-on-target tickets compliant.
    used = sum(minutes * (1440 // BUDGET[p]) for p, minutes in by_priority.items())
    return sum(by_priority.values()), used


def audit():
    friday = datetime(2025, 1, 3, 16, 30)
    assert business_minutes(friday, datetime(2025, 1, 7, 8, 30)) == 60
    start = datetime(2025, 1, 7, 8)
    case = [(start, "Open", "P2"), (start + timedelta(hours=4), "Escalate", "P1"),
            (start + timedelta(hours=6), "Resolve", "P1")]
    assert score(case) == (360, 1440)
    case.extend([(start + timedelta(hours=8), "Reopen", "P1"),
                 (start + timedelta(hours=8, minutes=1), "Resolve", "P1")])
    assert score(case) == (361, 1446)
    for ticket, _, _, events in generate():
        if ticket > 50:
            break
        used = 0
        for (cursor, state, priority), (end, _, _) in zip(events, events[1:]):
            while cursor < end:
                if (state != "Resolve" and cursor.weekday() < 5 and
                        cursor.date() not in HOLIDAYS and 8 <= cursor.hour < 17):
                    used += 1440 // BUDGET[priority]
                cursor += timedelta(minutes=1)
        assert score(events)[1] == used


def main():
    audit()
    rows, sample = [], []
    for ticket, team, issue, events in generate():
        duration, used = score(events)
        reopened = any(e[1] == "Reopen" for e in events)
        rows.append(dict(ticket=ticket, team=team, issue=issue, opened=events[0][0],
                         priority=events[0][2], final_priority=events[-1][2],
                         active_min=duration, budget_pct=100 * used / 1440,
                         reopened=int(reopened), breach=int(used > 1440)))
        if ticket <= 40:
            sample.extend((ticket, *event) for event in events)
    data = pd.DataFrame(rows)
    data.to_csv(OUT / "tickets.csv", index=False, float_format="%.3f")
    pd.DataFrame(sample, columns=["ticket", "timestamp", "state", "priority"]).to_csv(
        OUT / "events_sample.csv", index=False)
    summary = data.groupby("issue").agg(tickets=("ticket", "size"), breaches=("breach", "sum"),
                                        rate=("breach", "mean"), reopened=("reopened", "sum"))
    summary = summary.sort_values("breaches", ascending=False)
    assert summary.tickets.sum() == len(data) and summary.breaches.sum() == data.breach.sum()
    summary.to_csv(OUT / "sla.csv", float_format="%.6f")
    print(summary, data.groupby("reopened").breach.mean())


if __name__ == "__main__":
    main()
