# Should the reporting view refresh incrementally?

**Signed changes · Simultaneous updates · Exact distinct counts · 54 batches**

Count how many order lines a catalog change reaches and how many lines change in the same batch. With equal costs per visit, this selector used **123,794 visits** across 48 active batches, **57.02% fewer** than rebuilding every time. All policies skipped the six empty batches.

![Visits per change type and sensitivity of total modeled work to the cost of incremental processing](results/decision.png)

## Why the batch size can mislead

A report joins 6,000 synthetic order lines to a catalog of up to 80 products. Each site and product category needs its line count, distinct products, units and value in cents. Product zero appears on about 58% of generated lines. The reported value always uses the current catalog price. Removing a product temporarily excludes its lines from the inner join.

In [batch 2](results/batches.csv), one product change generated 6,936 visits because its old and new values each reached 3,468 lines. Add 26 visits for line edits and 36 for interactions to get 6,998 in total. Recomputing the entire report would scan only 6,000 lines. In batch 4, over a thousand changed lines required just 2,290 visits.

| Rule | Incremental batches | Rebuilds | Work at equal cost | Work at twice the delta cost |
|---|---:|---:|---:|---:|
| Always rebuild | 0 | 48 | 288,000 | 288,000 |
| Always incremental | 48 | 0 | 186,780 | 373,560 |
| Incremental up to 10% of source keys | 30 | 18 | 152,178 | 196,356 |
| Estimate affected lines from old keys | 36 | 12 | 131,200 | 139,588 |
| Include simultaneous changes | 30 | 18 | 123,794 | 139,588 |

Batch counts show the equal-cost decisions. One work unit equals one sequential line visit. Incremental visits cost one, two or four units in the sensitivity study. The modeled visit count excludes index maintenance, scheduling, SQL compilation, input preparation, output writes and the independent validation pass.

[Refresh policies](results/policies.csv) · [Every decision](results/refresh.csv) · [All group totals](results/report.csv)

## Why simultaneous changes matter

Let F denote order lines and D catalog rows immediately before a batch. Represent each replacement as a removal with weight −1 and an insertion with weight +1. The signed change in the joined rows is

```text
ΔF ⋈ D  +  F ⋈ ΔD  +  ΔF ⋈ ΔD
```

Omitting the final interaction would change reported value in **951 group–batch pairs**. The implementation combines changes per site, category and product before updating distinct counts. A product contributes one to that count whenever its supporting line count is positive, regardless of quantity.

The basic estimate counts changed signed lines plus the old line count for each signed catalog entry. The adjusted estimate adds the number of changed signed lines with the same key for each signed catalog entry. In batch 9 this raises the estimate from 5,854 to 7,174 and correctly triggers a rebuild. The selector uses counts available before applying changes. It chooses incremental work at equality. Its adjusted estimate exactly describes the loops in this implementation, so matching hindsight on this cost model is expected.

## Validation and limits

Seed 35001 generates small edits, skewed catalog updates, deletions, restorations and bulk changes. Six deliberate cases sit near the rebuild cutoff. After each batch, SQLite recomputes both the report and all product support counts from the complete base tables. The benchmark evaluates each selector using the same change history. It assumes indexed keys and complete before and after records.

[DBSP](https://arxiv.org/abs/2203.16684) gives a general framework for incremental relational computation. [Microsoft Fabric materialized lake views](https://learn.microsoft.com/en-us/fabric/data-engineering/materialized-lake-views/refresh-materialized-lake-view) can use different refresh strategies subject to eligibility. The policies here are local experiments. Validate actual execution plans, change volume and resource costs before setting a production cutoff.

## Reproduce

Run from this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```

[The script](run.py) generates all inputs locally, checks the results and rebuilds the tables and figure.
