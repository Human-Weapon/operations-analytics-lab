# Who waits when a maintenance backlog grows?

**Synthetic operations research case · 80 paired demand paths · 480 schedules**

A fictional service group has two pools of skilled hours and a backlog of independent maintenance orders. Should the planner take jobs in arrival order or balance criticality, outages and waiting time?

**Decision.** For this scenario, test the risk-and-age rule alongside a daily review of aging routine work. With regular capacity, average critical exposure fell from **295.6 to 17.9 open order-days**, while routine work aged 15 days or more rose from **0.5 to 26.1 order-days**. The queue changes who waits. Throughput changes by only half an order per 42-day simulation.

![Comparing critical exposure, downtime proxy and routine waiting under three capacity levels](results/exposure.png)

## Evidence at regular capacity

| Mean over 80 simulated paths | Oldest first | Risk and age | Paired change, 95% bootstrap interval |
|---|---:|---:|---:|
| Critical open order-days | 295.6 | 17.9 | −277.7 [−292.0, −264.0] |
| Downtime proxy, asset-hours | 16,237.8 | 4,354.5 | −11,883.3 [−12,411.4, −11,373.3] |
| Order-days past target | 726.6 | 608.1 | −118.6 [−128.9, −108.4] |
| Aged routine order-days | 0.5 | 26.1 | +25.6 [+20.9, +30.4] |
| Orders completed | 327.0 | 327.5 | +0.5 [+0.01, +1.04] |

Reducing daily capacity from 18 mechanical and 14 electrical hours to 15 and 12 increases aged routine exposure under the proposed rule to **143.4 order-days**. Raising capacity to 21 and 16 reduces that exposure to **5.3**. This sensitivity is a reason to monitor waiting times by priority before changing a schedule.

## Design

1. Generate 64 opening orders dated up to 12 days before the simulation and daily Poisson arrivals over 42 days. Expected arrivals increase from 6.9 to 8.6 per day in week three. Each order represents a distinct fictional asset and needs two to six hours of one trade.
2. Replay the same orders for both policies and each capacity scenario. Process whole jobs that fit the remaining hours of the assigned trade. Carry the rest forward. No future arrivals enter today's ranking.
3. The benchmark sorts by arrival. The proposed rule scores priority (20, 8 or 0), outage status (9), age (1.2 points per elapsed day) and days beyond the target (one point each). At 15 elapsed days the order enters an oldest-first override queue. Ties use arrival, then order code.
4. Count open orders after each day's work. Critical, high and routine targets are one, four and ten days. A routine order counts as aged when it remains open at the end of its 15th day. Each open outage contributes 24 asset-hours per night, a proxy that excludes repair time within a day. The reported maximum routine wait counts through closure or the end of the study for unfinished orders.
5. Calculate each policy difference within a path. Bootstrap the mean difference with 2,000 resamples of whole paired paths to preserve dependence between days. Intervals describe simulation uncertainty conditional on the generator and scheduling assumptions.

The audit reconstructs daily skill consumption from closure records, verifies order balances and independently recomputes exposure from arrival and completion dates. The synthetic model omits travel, permits, job dependencies and physical hazards. Its priority scale is a hypothetical planning assumption.

## Reproduce and inspect

Run from this directory with Python 3.13. Demand seeds run from 8100 to 8179.

```sh
python -m pip install -r requirements.txt
python run.py
```

[Source](run.py) · [Summary and intervals](results/comparison.csv) · [All replications](results/replications.csv) · [Example orders](results/example_orders.csv) · [Example daily ledger](results/example_days.csv)
