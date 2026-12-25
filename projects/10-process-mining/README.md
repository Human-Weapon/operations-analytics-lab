# Purchase-to-pay event reconstruction

**Synthetic process mining · 750 orders · 6,084 events · 1,213 invoices**

Where does the payment clock stop moving? Receipts remain the binding constraint for **61,919 invoice-hours** beyond the final approval. A repeated approval adds **22,390 hours** beyond the time when the first approval and the required goods were both available. Inspect the long receipt delays before redesigning approvals.

![Median and 90th percentile by process variant](results/decision.png)

## Reconstructing the path

Every purchase order has two receipt events and one or two invoices. Sorting by arrival, each invoice claims its quantity from cumulative receipts. A payment becomes eligible only when received units cover its claim and its last approval is in. Matching every incoming invoice against the entire order would count some receipts twice.

The generator creates a separate answer key before shuffling the log. Reconstruction uses the event records alone. It checks invoice identity, order quantity conservation, receipt eligibility, last approval, paid units and release hour. The [sample log](results/events_example.csv) covers 20 orders. [All invoice paths](results/invoice_paths.csv) include both exclusive wait components.

## Decision limits

Among first-pass approvals, the median time to pay is 42 hours for split invoices and 89 hours for single invoices. With reapproval the corresponding medians are 190 and 188 hours. The upper tail still differs. The 90th percentiles are 228 and 287.5 hours with reapproval. [Four variants](results/variants.csv)

The waiting components are invoice-hours that can overlap in calendar time across different cases. They exclude the first approval cycle and the scheduled payment delay. This study assumes FIFO allocation and complete logs. Observing a faster variant does not establish the effect of changing an actual invoice policy.

## Reproduce

Run `python -m pip install -r requirements.txt` then `python run.py`. The script checks all 1,213 reconstructed traces against the simulated answer key after randomizing row order.
