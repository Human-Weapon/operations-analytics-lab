# Which truck should get the next open dock?

**Synthetic inbound operations · Receding-horizon scheduling · 2,560 trucks on 80 unseen days**

Test **queue scheduling with a one-hour priority guard** alongside the existing dispatch desk. It saved a modeled **$155.95 per day** against oldest-first dispatch while keeping the 95th percentile wait at 120 minutes. Keep the current rule in control during the trial. The share waiting over an hour increased from 18.16% to 19.77%.

![Estimated daily savings and changes in the share of bulky trucks waiting over two hours, compared with oldest-first dispatch](results/decision.png)

| Dispatch rule | Mean daily cost | Outsourced trucks | Wait p95 | Longest wait | Bulky trucks waiting over 2 hours |
|---|---:|---:|---:|---:|---:|
| Oldest first | $1,343.55 | 192 | 120 min | 210 min | 33 / 608 |
| Queue only | $1,011.18 | 169 | 135 min | 315 min | 102 / 608 |
| With bookings | $1,059.70 | 170 | 135 min | 315 min | 127 / 608 |
| **Queue + guard** | **$1,187.60** | **184** | **120 min** | **225 min** | **35 / 608** |
| Bookings + guard | $1,206.25 | 183 | 120 min | 225 min | 41 / 608 |

The cheapest rule cut mean chilled waits from 37.0 to 13.5 minutes, but bulky loads waited 56.6 minutes on average, up from 38.7. Compared with that rule, adding the guard cost $176.43 per day and cut the count of bulky trucks waiting more than two hours from 102 to 35. Their average wait fell to 43.5 minutes. [All trucks](results/summary.csv) · [Results by load type](results/loads.csv)

## What the dispatcher knows

Each day has 28–36 trucks, clustered bookings, a shared delay shock, individual arrival errors and random unloading times. The generator uses seed 19073 and the day index. Days 0–55 provide frozen [median delays and service times](results/estimates.csv). All rules face identical arrivals and potential durations on days 56–135.

| Door | Operating window | Eligible loads |
|---|---|---|
| West | 06:00–14:00 | Dry and bulky |
| East | 06:00–14:30 | Dry and chilled |
| Flex | 07:00–15:00 | All three |

Every 15 minutes, the dispatcher observes check-ins and completions. Each door takes one truck at a time. Starts require room for the longest possible service, 60 minutes for dry or chilled and 75 for bulky. At 15:00 an outside yard accepts the remaining queue for $240 per truck. All waits run from check-in to service or handoff. Each 15 minutes costs $4 dry, $22 chilled or $6 bulky. Regular payroll is fixed.

1. **Oldest first** starts as many eligible trucks as possible. Among those assignments it prefers the earliest check-ins, breaking ties by truck ID, then door order.
2. **Queue only** scores every such maximum-size assignment. It estimates active jobs’ remaining times from their starts and historical medians, allowing at least one more tick. It projects the remaining queue through closing in arrival order, assigning each truck its earliest available compatible door. Only the current starts are binding. The dispatcher replans next tick.
3. **With bookings** adds expected arrivals to that projection using appointment times plus historical median delays, bounded below by the next tick. Actual future arrivals and service lengths stay hidden. Both projections are heuristics.
4. **The guard** compares assignments within the current queue. Any truck that has waited at least an hour and would start under oldest-first right now must start. Door choice can still change. Earlier decisions change who is waiting, so a truck can still start later than in the separate oldest-first simulation.

## When the rule failed

The guarded queue cost more on **12 of 80 days**. On day 72, chilled truck 6 arrived at 13:15. Oldest first started it at East at 13:30 for $22 in waiting cost. The guarded queue sent it outside at 15:00 for $394 including the handoff. Total daily cost rose from $730 to $1,022. [Exceptions](results/exceptions.csv) · [Daily costs](results/days.csv) · [Truck ledger in 15-minute ticks from 06:00](results/dispatches.csv)

The [paired bootstrap](results/paired.csv) resamples 80 whole days 5,000 times with seed 19074, recomputing truck shares from counts. The guarded queue’s 95% percentile interval for daily savings is **$108.45 to $204.63**. The change in bulky waits over two hours is **+0.33 percentage points** with an interval of **−0.84 to +1.52**. Adding bookings to the unguarded queue raised mean cost by $48.53 per day, with an interval spanning zero.

These comparisons assume independent days, fixed rates, bounded service and unlimited outside capacity. The intervals condition on one training sample. Before rollout, check actual detention charges, yard availability, door downtime and wait distributions by load type on fresh days.

## Reproduce

Run in this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```

[The simulator](run.py) audits every shift for conflicts, incompatible or premature starts, shift overruns, avoidable idling and cost reconciliation. Tests include simultaneous arrivals, closing boundaries, priority protection and a replay that changes hidden arrivals and durations while checking earlier decisions.
