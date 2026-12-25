# Why did higher sales produce less contribution?

**Commercial analysis · Synthetic quarterly results · Python and Power BI**

Net sales rose from $6,505,060.69 to $7,154,739.47. Contribution fell **$166,379.67**. Review the decline in Repair sales mix and renegotiate unit costs before increasing order volume.

![Waterfall reconciling both quarterly contribution figures](results/decision.png)

| Effect | USD | Basis |
|---|---:|---|
| Q1 contribution | 2,039,088.56 | Net sales less retained product cost and return handling |
| Volume | +278,819.05 | Q1 mix applied to Q2 total units, at Q1 unit contribution |
| Mix | −272,391.49 | Remaining change in SKU units at Q1 contribution |
| Price | +159,499.00 | Q2 shipped units × change in selling price |
| Cost | −277,838.94 | Q2 shipped units × negative change in unit cost |
| Returns | −54,467.29 | Change in reversed contribution and handling |
| Q2 contribution | **1,872,708.89** | Verified from Q2 transactions |

## How to examine the result

Open [Contribution.pbip](powerbi/Contribution.pbip) from a local copy of the whole folder in Power BI Desktop. Refresh, select Repair and review its **−$223,857.75** net change. The family’s mix effect is −$333,578.46. Its higher prices and the contribution from overall growth partially offset that change. The remaining three families together gain $57,478.08. Family filters retain the company-wide mix baseline so every subset adds back to the same bridge.

The distributor sells a fixed set of 120 SKUs. Every returned item receives a full refund, re-enters stock at cost and incurs $4 in handling. The bridge allocates price and cost changes using Q2 units. Alternate sequencing would reassign some interaction terms. This is a contribution analysis before overhead.

## Reproduce

Run `python -m pip install -r requirements.txt` and `python run.py`. The generator writes [quarterly inputs](results/sales.csv), [SKU contributions](results/bridge_cents.csv) and [totals](results/pnl_cents.csv). An unchanged-quarter test requires every effect to vanish. Per-SKU volume rounds to cents and mix takes its exact complement. All 120 lines must reconcile to the cent. [Report generator](../../tools/build_reports.py)
