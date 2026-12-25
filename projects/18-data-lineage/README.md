# Which warehouse KPIs can still refresh after a source failure?

**SQLite · Column lineage · Data contracts · 11 synthetic incidents**

At the fictional Depot 18 warehouse, a renamed price field interrupted the shipment value calculation. Six other KPIs could still refresh. Across a simulated day, tracing each failure to the KPIs that depend on it **avoided 69 unnecessary holds**. Both policies withheld all 50 affected readings.

![Four checks per hour show when the blanket policy and each individual KPI retained the previous hour’s reading](results/decision.png)

## What the warehouse team would see

At 07:10 the stock dashboard showed **111 fragile units** for 07:00 alongside a shipment value of **$3,517.60** still labeled 06:00. A corrected catalog arrived at 07:32. At 07:40 the value advanced to **$3,813.60** for 07:00. A dashboard permitting this mix needs an explicit timestamp on every KPI. Any calculation that combines readings must use inputs from the same hour.

| Measure | Blanket hold | Column lineage |
|---|---:|---:|
| Current at the first deadline | 21 / 84 | 59 / 84 |
| Current across all checks | 217 / 336 (64.58%) | 286 / 336 (85.12%) |
| Held despite no affected dependency | 69 | 0 |
| Affected readings released as current | 0 | 0 |
| Mean age of a displayed value | 53.75 min | 41.43 min |
| 95th percentile age | 85 min | 85 min |

The first deadline is ten minutes after hour end. Three more checks follow at +25, +40 and +55 minutes. Each of the 12 hours contributes seven KPIs at each check, including retries. Age measures minutes since the displayed hour ended. The identical 95th percentiles show why selective release alone cannot resolve long source delays.

[Policy comparison](results/policies.csv) · [All release decisions and timestamps](results/decisions.csv) · [Independent hourly totals](results/truth.csv)

## How the release gate works

The [generator](fixtures.py) uses seed 18027. Each hour has a planned extract of 96 pick records, 12 catalog items and 8 worker records. Each feed supplies a full hourly snapshot. Only the latest delivery for the target hour received by the check time is eligible. A missing feed fails the freshness check. The gate also checks physical schema, non-null fields, row counts, key uniqueness, SKU references, allowed values and a positive denominator for productivity.

The [SQL models](warehouse.py) form a directed acyclic graph. SQLite's authorizer records column reads when compiling each expression, filter and join condition separately. Each model also has an `@rows` node for row membership and multiplicity. This captures dependencies even for `COUNT(*)`. Missing fact identities or short extracts invalidate the whole row set.

| Dashboard | Calculation | Failure example |
|---|---|---|
| Flow | Count shipped jobs, sum units and count shipped jobs over 180 seconds | A text duration holds only the slow count. An invalid shipment state affects every calculation that uses shipped jobs. |
| Stock | Join shipped jobs to the catalog by SKU, then sum value in cents and units flagged as fragile | A duplicate SKU could multiply rows. Both totals are held. |
| Labor | Sum picking minutes and divide shipped units by picking hours | A late labor extract holds both. Integer division truncates `uph_x100` to whole hundredths of a unit per hour. |

The blanket policy freezes all seven values after any contract failure. Selective quarantine follows every failed ancestor through the graph, skips invalid row sets and removes blocked expressions before SQL execution. Both policies retain the last verified value and its hour. At 14:40, corrected labor minutes could refresh while a short pick extract still blocked productivity. At 16:10 a null audit tag triggered an alert without affecting any KPI.

[Full SQL for a clean hour](results/build.sql) · [Direct dependencies](results/lineage.csv) · [Delivery manifest](results/deliveries.csv) · [Contract checks](results/contracts.csv) · [Faults and recovery](results/incidents.csv)

## How the tests look for missed dependencies

- **Independent calculation.** A Python loop computes all seven KPIs from intact records. Every served value must match the reference for its displayed hour. All 11 faults must clear at the first check at or after the arrival of the clean snapshot.
- **Sensitivity.** Change each of 12 columns individually and remove one row from each source in the first clean hour. Compare Python and unguarded SQL, then compare the affected KPIs with the graph. The [15 probes](results/sensitivity.csv) found zero missing dependencies. Removing the two row filters from the graph missed eight source-to-KPI effects. Removing the join conditions missed four.
- **Physical failures.** Drop each column and then each entire feed in separate runs. Verify the exact set of surviving KPIs and their values. Losing an identity field blocks the corresponding facts even though renumbering a valid identifier leaves the totals unchanged.
- **Time boundary.** Repeat every check with future deliveries removed and the remaining arrivals in reverse order. The selected snapshots, failures, blocked paths and query results must match.

This is a stress test with deliberately frequent incidents, one healthy opening hour and repairs within the same hour. Its rates depend on that schedule. A plausible but incorrect price can pass these contracts. The dependency compiler covers the six declared models. New query structures and contract rules need additional probes before relying on selective publication.

Schema tests cover declared changes in batches that load into SQLite `STRICT` tables. A mismatched value inside a column can be converted during insertion or abort the load before contracts run. Handling rejected files would require a separate ingestion check.

## Reproduce

Run from this folder with Python 3.13, SQLite 3.37 or newer and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```

[The script](run.py) regenerates the eight CSV tables, the clean SQL plan and the figure locally. SQLite databases exist only in memory.
