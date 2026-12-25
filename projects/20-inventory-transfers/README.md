# Which five transfers should receiving investigate first?

**Inventory in transit · SQLite window functions · FIFO allocation · Four simulated warehouses**

For a supervisor with time to investigate five transfers, start with the largest overdue balances and check the receiving log before contacting dispatch. Once late records arrived, the same five references still covered **$13,799.60** overdue at the decision hour. Starting with the longest delays covered **$7,327.00**. The difference of $6,472.60 measures additional inventory value under review. The simulation estimates neither recovery nor savings.

![Five transfers selected by value and five selected by delay, with amounts cleared by later postings shown separately](results/decision.png)

## Five calls with the information available at hour 312

A dispatcher can ship one order in several loads and split each load across receipt entries. Every unreceived dispatch quantity retains its own departure hour and origin cost. A layer becomes overdue when its age **exceeds** the transfer's allowance of 24, 36 or 48 hours. For each transfer, sum the overdue value across lots or take the largest delay among open layers. Break ties by transfer ID.

| Ranking at hour 312 | Five selected references, in order | Overdue value shown then | Same references after late postings |
|---|---|---:|---:|
| Largest value | T071, T031, T088, T029, T040 | $21,479.55 | $13,799.60 |
| Longest delay | T071, T011, T032, T052, T043 | $7,327.00 | $7,327.00 |

The [call lists](results/calls.csv) keep the original five slots even if a transfer clears. Sum `review_cents` and `verified_cents` by rule. All CSV monetary fields use **integer US cents**. The table and chart show USD.

This is a single round of calls at hour 312. Hour 240 illustrates how to reconcile an earlier balance. For repeated rounds, exclude open investigations or set a follow-up interval before ranking the remaining transfers.

**Why T031 needs a paperwork check.** At hour 312, Mesa appeared to be missing seven units from lot A and 49 from lot B, worth $5,230.75. [Receipt events](results/events.csv) 248, 251, 253 and 254 had already occurred. They posted between hours 322 and 344. Together they cleared the entire balance.

## Which hour does each balance describe?

Each [snapshot](results/summary.csv) includes physical events through `as_of` posted through `known`. Both boundaries are inclusive. Receipt posting can lag by up to 72 hours. Dispatches post immediately.

| Snapshot | Physical hour | Records through | In transit | Overdue units | Overdue value |
|---|---:|---:|---:|---:|---:|
| close | 240 | 240 | 2,210 | 1,674 | $76,913.15 |
| revised | 240 | 312 | 1,620 | 1,128 | $53,315.50 |
| review | 312 | 312 | 2,143 | 1,628 | $67,325.65 |
| verified | 312 | 384 | 1,667 | 1,264 | $51,146.45 |

The revised close and the live review use the same posting cutoff. The live review also includes physical movements in hours 241–312 and another 72 hours of aging. To reproduce a hindsight ranking, filter the [queue](results/queue.csv) to `value_rank <= 5` within one snapshot and sum `overdue_cents`. Rebuilding the list for the revised hour 240 gives **$21,021.55**. Rebuilding it for the verified hour 312 gives **$18,616.55**. Both use information unavailable at their respective decision hours. Only the frozen call lists measure performance.

## Following the units

The [SQL](reconcile.sql) first checks the transfer, lot and receiving site. Within each transfer and lot it orders movements by event hour, dispatch before receipt, then event ID. The largest positive excess of cumulative claims over dispatches is the running quantity held for investigation. Subtract that amount from cumulative claims to obtain accepted receipts. Overlapping cumulative unit intervals then assign receipts to the oldest eligible dispatches.

- **Partial receipts.** T003 receipt 14 covers 12 units from dispatch 12 and three from dispatch 13. The [allocation ledger](results/matches.csv) preserves both matches.
- **Excess claims.** T001 lot A claimed 14 units when only ten had shipped. Four remain on hold even after a later dispatch. The [exceptions](results/exceptions.csv) also isolate a wrong destination, an unplanned lot and an unknown transfer. These 16 claimed units stay outside booked receipts.
- **Conservation.** At the live review, 7,513 requested units split into 284 unsent, 5,086 received and 2,143 in transit. Across sites, 45,857 on hand plus 2,143 in transit equals 48,000 opening units. Inventory retains the dispatch site's carrying cost. The network total remains $1,940,880.00.

[Dispatch layers](results/layers.csv) · [Requested quantities by lot](results/by_lot.csv) · [Site balances](results/positions.csv) · [Opening stock](results/stock.csv) · [Transfer routes](results/transfers.csv) · [Order plan](results/plan.csv)

## Reproduce and audit

Run from this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```

[The script](run.py) uses seed 20031 to generate 100 transfers, 159 order lines and 836 movement records. It rebuilds twelve CSV files and the figure. A separate Python queue matches receipts one at a time. The audit checks every match, exception, layer, site position and ranking, plus conservation of units and cents for each SKU and lot. It repeats each snapshot with future records removed and the remaining inputs reversed.

The exercise assumes one SKU per transfer, known plans, interchangeable units within a lot, sufficient opening stock for every dispatch and no outbound reuse of receipts. FIFO assigns ledger quantities without identifying individual packages. Outstanding balances may reflect delays, missing paperwork or physical shortages. Confirm custody before adjusting stock. The five-call comparison assumes equal investigation effort and ignores urgency, spoilage and stockout costs.
