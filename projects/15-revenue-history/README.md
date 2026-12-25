# Revenue history | Reconstructing a monthly close

**Synthetic data warehouse · SQL, DuckDB, SQLite and Python**

A service provider wants to explain why a historical dashboard changed. The business date determines which rates apply to work delivered in a month. The recording date determines which information the analyst could have seen at close. The warehouse retains both dates so that finance can reproduce either view.

**For this case, publish** the original and revised values together, with separate columns for volume, rate corrections and regional transfers. The six monthly closes changed by **+$7,266.02** in total billed services. Recoding customers shifted amounts between regions while leaving the portfolio total intact.

![Net billing revisions by service month and regional reallocations](results/restatement.png)

## Reconciliation

| January–June 2025 | Illustrative USD |
|---|---:|
| Billed at original close | $1,401,165.80 |
| Reallocation across regions | $0.00 net |
| Quantity corrections at original rates | +$6,892.32 |
| Rate corrections on revised quantities | +$373.70 |
| Restated billing through August 31 | **$1,408,431.82** |

From 648 invoices, 316 had a change in quantity, price, region or booked collections. The cash columns show receipts effective by the end of the invoice's service month and visible by each information cutoff. Late postings raised that figure from $746,305.79 to $840,697.66. Cash and billed services answer separate questions.

## How to audit a revision

The first row in the [invoice change ledger](results/invoice_changes.csv) carries contract K000's January 1 service. Its quantity was revised from 47 to 49 on February 5, the first day **excluded** from January's close. The new unit rate, $71.15, was entered in April and applied retroactively. A May update transferred the original $3,384.00 from East to West. Adding two units at $72.00 and repricing all 49 units by −$0.85 gives a revised bill of **$3,486.35**.

- [Original and restated invoice snapshots](results/invoice_snapshots.csv) contain both versions of every line, including the recording dates selected for quantity, region and price.
- [Regional bridge](results/region_bridge.csv) reports the transfer at the original amount. Volume and rate effects accrue to the corrected region. This convention assigns the interaction between quantity and price to the rate effect.
- [Monthly close](results/monthly_close.csv) reports every period and the two exclusive cutoffs. All currency amounts in the CSV files use integer cents.

## Design and checks

The [schema](schema.sql) contains 36 fictitious customers, 54 contracts, six service months, two invoices per contract per month and two receipt events per invoice. A deterministic generator creates the source histories from scratch.

The [snapshot query](close.sql) selects records whose valid interval includes the service day and whose recording date precedes the cutoff. At monthly close the cutoff is the fifth of the next month. For restatement it is September 1. ISO date strings sort chronologically. Rates change on April 1, with the first schedule ending exactly when the second starts. Corrections preserve the affected schedule's boundaries. The query reduces each dimension to one applicable version per invoice and aggregates receipts before joining.

An independent Python reconstruction checks all fields on every invoice. The runner verifies 108 unique lines per month, exact cutoff exclusions, restoration of the original view after restatement, every change bridge and the zero-sum transfer constraint. Both SQLite and DuckDB produced the same four CSV reports. The fixed business rules treat service units times the applicable price as billed value. Formal accounting treatment, tax, changing schedule boundaries and invoice cancellations are beyond this exercise.

## Reproduce

Use Python 3.11 or newer with assertions enabled. Run these commands from this directory.

```bash
python -m pip install -r requirements.txt
python run.py
python run.py --engine duckdb --verify
```

The first run builds an in-memory SQLite warehouse, writes the reports and renders the chart. Verification reconstructs the warehouse in DuckDB and checks every reported field against the saved CSV files. To check the committed reports using only Python's standard library, run `python run.py --verify` before regenerating any files.
