# When is it worth rewriting a Parquet file?

**Query planning · Eight physical layouts · 131,072 synthetic order lines**

Keep the warehouse extract ordered by 16-day bands and then item unless a sustained change in demand justifies a rewrite. With 48 item-only queries, switching after the first 12 reduced modeled data movement by **39.63%** including the rewrite. When date filters returned immediately after the pilot, the same rule moved **5.22 times** as many bytes as keeping the file.

![Candidate data by sort order and cumulative modeled bytes before and after one rewrite](results/decision.png)

## A decision made after 12 queries

DuckDB writes each candidate to a temporary uncompressed Parquet file. Each combines one ordering with 2,048 or 8,192 rows per group. The orders are random arrival, day then item, item then day, and 16-day band then item then day. A sequence ID breaks ties before export. All rows contain a day, item and quantity.

The 48 training queries contain 36 date ranges, eight item ranges and four intersections. Date filters span four of 128 days. Item filters span 32 of 1,024 items. The initial choice minimizes training bytes, selecting 2,048-row bands. Each test starts from that same file. The pilot selects the layout with the smallest candidate volume on queries 1–12, using precomputed metadata. It commits to that choice for the next 36 queries, even if demand reverses.

| Test workload | Keep layout, bytes | Pilot policy, bytes | Decision |
|---|---:|---:|---|
| Same mix, new predicates | 1,941,314 | 1,941,314 | Keep bands |
| Swap day and item frequencies | 2,695,826 | 2,695,826 | Keep bands |
| Item only | 3,286,304 | 1,983,971 | Switch to item first |
| 12 item queries followed by 36 date queries | 2,247,805 | 11,735,284 | Switch misfires |

[Policy costs](results/policies.csv) · [All layouts](results/workloads.csv) · [Query ledger](results/queries.csv) · [Parquet metadata](results/row_groups.csv)

## What the benchmark counts

A group survives if its day and item min–max ranges both intersect the query. Sum its three encoded column chunk sizes, counting repeated reads. If the sort changes, add one full input read and one full output write, **628,571 bytes** in these tests. For the item-only run, the pilot uses 866,486 bytes and the last 36 queries use 488,914. The hindsight column chooses a single layout for all 48 queries and charges any rewrite up front.

[DuckDB exposes row-group statistics](https://duckdb.org/docs/2.0/data/parquet/metadata.html). The experiment takes inspiration from [Yang et al. on workload-aware block selection](https://arxiv.org/abs/2004.10898). [Fabric liquid clustering](https://learn.microsoft.com/en-us/fabric/data-engineering/liquid-clustering) addresses a related question at the file level. This study runs locally and models row-group eligibility. It does not measure physical reads, execution time or cloud charges. The comparison assumes candidate metadata is available from prior design tests. Sorting CPU, pilot preparation, caching and operational disruption would affect a deployment.

## Checks

Seeds 31001 and 31002 separate the data and query generators. For all 1,920 layout–query pairs, full readback must match the original NumPy counts and quantities. Every group with a qualifying row must survive pruning. DuckDB also runs the first three queries of each phase against each file. Pilot choices must be reproducible from their 12-query prefixes.

## Reproduce

Run from this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```

[The script](run.py) generates all inputs locally, checks the results and rebuilds the tables and figure.
