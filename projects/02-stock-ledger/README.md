# Cycle counts with late inventory postings

**Synthetic inventory ledger · SQL · Python · Power BI**

At the day-60 count, **111 of 240 SKU locations** disagree with the book balance. After late entries arrive, 89 discrepancies clear, leaving 22 lines for a physical recount. Their gross exposure is **$3,299.21**. It is an investigation priority, not a booked loss.

![Residual differences by SKU and stock location](results/decision.png)

## How the reconciliation works

1. Generate 16,361 ledger entries covering 80 products and three sites. Transfers and quarantine moves have equal and opposite legs. Customer returns enter hold stock. Receipts enter free stock. The generator tracks the physical balance separately. [One SKU's entries](results/sample_ledger.csv)
2. Use the [cutoff query](reconcile.sql) to compare the original view at day 60 with a later reconstruction of that same day. The latter includes all subsequently posted transactions effective on or before day 60. Later physical activity stays out of both views.
3. Evaluate residual units as counted minus reconstructed stock. Sort recounts by absolute residual times unit cost. Positive differences indicate excess stock. For example, S025 at East has 7 available and 68 held units. The count of 80 leaves five excess units at $83.46 each. [All 240 positions](results/reconciliation.csv)

## Supervisor view

Open [Inventory.pbip](powerbi/Inventory.pbip) from a local copy of the full folder in Power BI Desktop and refresh the embedded synthetic table. Select a location or disposition to filter the detail. The report includes six DAX measures. Trace the largest line from the count to its gross exposure before approving an adjustment.

The scenario assumes all delayed postings eventually arrive. It excludes open in-transit transfers and serialization. A production reconciliation would also need cutoff ownership, recount sign-off and a policy for unresolved transfers.

## Reproduce

Run `python -m pip install -r requirements.txt` then `python run.py`. The checks cover paired transfers, nonnegative component stock, conservation, unique SKU/site keys and equality to independently maintained balances. The SQL query never sees the generator's known physical totals. [Power BI builder](../../tools/build_reports.py)
