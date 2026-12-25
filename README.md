# Operations & Data Analytics Lab

**40 reproducible case studies in continuous improvement, operations research and data engineering.** All business scenarios, devices, workers, prices and observations in these experiments are simulated. The numbers below describe model outcomes under stated assumptions.

## Start with a difficult decision

| Your focus | Study | What could change the decision? |
|---|---|---|
| Plant leadership | [Release control in a reentrant factory](projects/25-fab-release/) | A short factory cycle can conceal a long wait before release. Follow the customer clock. |
| Quality engineering | [A split-plot experiment with a Minitab check](projects/36-split-plot/) | A detectable effect can still fall short of what a process change costs. |
| Operations research | [Contingency rail capacity](projects/22-river-rail/) | Reserving capacity costs more in 237 of 360 weeks, yet reduces average cost. |
| Applied data science | [Regional campaign measurement](projects/26-campaign-lift/) | Spillover into just two comparison markets reverses the estimated return. |
| Data engineering | [Recovering two event streams](projects/34-stream-joins/) | Draining an older queue avoids 308 false alerts but delays genuine exceptions. |

Each study includes a decision, an alternative, a reproducible experiment and a limit on its interpretation. For the full set of new studies, see [research studies 21–40](#research-studies).

## Three ways to explore the work

| Area | Decision | Evidence |
|---|---|---|
| **Operational excellence** | Would one more packer pay for a shift? Under a 25% demand surge, modeled cost fell by **$689 per shift**. On a regular day the same hire added $136. | [Dispatch study](projects/01-dispatch/) · [A3 report](projects/01-dispatch/results/a3.pdf) |
| **Industrial quality** | Can a precise gage still read high? A crossed study passed the precision screen. Reference measurements uncovered **23.92 µm of bias**. | [Minitab and Python](projects/06-pipe-quality/) · [Study chart](projects/06-pipe-quality/results/study.png) |
| **Predictive analytics** | Which pump failures can planners anticipate? The multisensor rule flagged **74 of 104 failures** between 48 and just under 96 hours ahead, versus 58 for vibration alone. Of its 231 visits, 157 had no matching failure. | [Out-of-time test](projects/13-predictive-maintenance/) · [Alert ledger](projects/13-predictive-maintenance/results/alert_audit.csv) |

[![A3 decision report showing simulated warehouse flow, policy trade-offs and pilot design](projects/01-dispatch/results/a3.png)](projects/01-dispatch/results/a3.pdf)

## Supply chain and workforce decisions

| Case | Question | Methods |
|---|---|---|
| [Inventory reconciliation](projects/02-stock-ledger/) | Which count differences survive late postings? | SQL cutoff logic, Power BI, DAX |
| [Inbound dock scheduling](projects/19-dock-scheduling/) | Which truck gets the next door when the cheapest schedule leaves bulky loads waiting? | Rolling decisions, matched simulations, queue priorities |
| [Inventory in transit](projects/20-inventory-transfers/) | With just five calls, which overdue transfers should receiving investigate? | SQLite window functions, FIFO allocation, inventory conservation |
| [Supplier risk](projects/04-supplier-risk/) | How much should a buyer pay to reduce shortage risk? | Integer enumeration, CVaR, stress testing |
| [Demand and inventory](projects/05-demand-inventory/) | How much working capital does a higher fill rate require? | Rolling forecasts, intermittent demand, policy replay |
| [Shift scheduling](projects/07-staffing/) | How many agency shifts are necessary during absences? | OR-Tools CP-SAT, skill and rest constraints |
| [Forecasting tomorrow's staffing needs](projects/16-workload-forecast/) | How likely must a demand surge be to justify extra coverage? | Probability calibration, cost-sensitive decisions, paired weekly bootstrap |
| [Maintenance backlog](projects/08-maintenance-priority/) | Which jobs wait longer under a risk-based queue? | Paired simulation, bootstrap intervals |
| [Purchase-to-pay](projects/10-process-mining/) | Which delays come from receipts and which from approvals? | Process mining, event sequencing, conformance checks |

## Business intelligence and experiments

| Case | Question | Methods |
|---|---|---|
| [Service performance](projects/03-service-levels/) | Which issue has the most breaches, and which has the highest rate? | SLA clocks, Tableau Hyper, [offline dashboard](projects/03-service-levels/results/dashboard.html) |
| [Margin bridge](projects/11-margin-bridge/) | How did contribution fall while sales increased? | Price, volume and mix decomposition, Power BI |
| [Delivery reminders](projects/12-delivery-experiment/) | Does a detectable reduction in failed deliveries justify rollout? | Matched randomization, power simulation, financial thresholds |
| [On-time delivery and route mix](projects/17-service-mix/) | Why did the network rate fall when all 12 depot and route combinations improved? | Simpson’s paradox, fixed-mix weighting, Power BI and DAX |

## Data engineering and reliability

| Case | Question | Methods |
|---|---|---|
| [Receipt pipeline](projects/09-incremental-pipeline/) | Does replaying a corrected batch double-count receipts? | DuckDB transactions, [Spark notebook](projects/09-incremental-pipeline/spark_receipts.ipynb) |
| [Sensor stream](projects/14-sensor-stream/) | Can a closed hourly total recover from an outage? | Event time, checkpoints, SQLite, late corrections |
| [Revenue history](projects/15-revenue-history/) | What was known at month-end, and what changed later? | Bitemporal SQL, SQLite and DuckDB |
| [Warehouse KPI lineage](projects/18-data-lineage/) | Which metrics can still refresh if one source fails? | SQLite, column lineage, data contracts and fault injection |

## Research studies

### Industrial planning under uncertainty

| Case | Decision | Challenge |
|---|---|---|
| [21 · Fleet charging](projects/21-depot-charging/) | Set a monthly peak with uncertain nightly returns. | Check dynamic programming against a perfect-information bound. |
| [22 · River and rail](projects/22-river-rail/) | Reserve rail blocks before river capacity is known. | Compare Benders cuts with a full stochastic program and unseen weeks. |
| [23 · Cutting stock](projects/23-remnant-cutting/) | Open an extra bar now to preserve useful offcuts. | Check material balance and change the next order mix. |
| [24 · Returned components](projects/24-core-bidding/) | Buy another quality report or bid immediately. | Price information under correlated quality and changing priors. |
| [25 · Factory release](projects/25-fab-release/) | Limit lots or remaining work at the bottleneck. | Reconstruct waiting inside and outside the factory. |

### Statistical decisions and counterfactuals

| Case | Decision | Challenge |
|---|---|---|
| [26 · Geographic lift](projects/26-campaign-lift/) | Renew a regional campaign. | Stress synthetic controls with spillovers and placebos. |
| [27 · Lead-time coverage](projects/27-lead-time-coverage/) | Promise a date when the order mix changes. | Test weighted and family-specific conformal bounds. |
| [28 · Quote conversion](projects/28-quote-conversion/) | Reserve production slots for open quotes. | Separate cancellation from censoring with competing risks. |
| [29 · Print routing](projects/29-print-routing/) | Price a routing policy before switching. | Compare doubly robust estimates under sparse exploration. |
| [30 · Overflow risk](projects/30-buffer-overflow/) | Size a buffer for a rare-event target. | Check importance sampling against an exact recursion and clustered demand. |

### Data systems and performance

| Case | Decision | Challenge |
|---|---|---|
| [31 · Parquet layout](projects/31-parquet-layout/) | Decide when a rewrite pays for itself. | Price candidate bytes and rerun after a workload reversal. |
| [32 · Join skew](projects/32-join-skew/) | Split busy keys within a replication budget. | Rotate the keys, measure imbalance and verify every pair. |
| [33 · Tail latency](projects/33-tail-latency/) | Alert when the global p99 exceeds a fixed threshold. | Compare counts and mergeable histograms with exact ranks. |
| [34 · Stream joins](projects/34-stream-joins/) | Declare a missing acknowledgment after a feed stalls. | Replay out-of-order events against a complete SQL join. |
| [35 · Materialized views](projects/35-view-refresh/) | Refresh a report incrementally or rebuild. | Track simultaneous changes on both sides of a join. |

### Experimental design and reliability

| Case | Decision | Challenge |
|---|---|---|
| [36 · Batch trials](projects/36-split-plot/) | Change an oven setting. | Check restricted randomization with 4,096 assignments and Minitab. |
| [37 · Incoming inspection](projects/37-receiving-risk/) | Reduce sampling without breaching two risk limits. | Derive finite-lot curves and solve for minimum detection sensitivity. |
| [38 · Process drift](projects/38-serial-drift/) | Set a false alarm budget for correlated readings. | Compare calibrated CUSUM charts when serial dependence changes. |
| [39 · Joint quality](projects/39-joint-conformance/) | Minimize press cost subject to two quality requirements. | Confirm response surfaces on fresh runs and change incoming material. |
| [40 · Accelerated life](projects/40-accelerated-life/) | Assess a 700-hour durability promise. | Challenge censored Weibull projections below the tested stress range. |

## Reproduce the evidence

Each case has a decision brief, source code, input assumptions, machine-readable results and an audit. Open a project above to inspect it directly. To repeat the computations, use Python 3.13 in a clean virtual environment at the repository root.

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests
python tools/reproduce.py --jobs 2
```

To follow the staffing decision from the warehouse simulation to the next-day forecast, run `python tools/reproduce.py 1 16`. Keep Python assertions enabled.

| Check | What it verifies |
|---|---|
| [Rebuild](tools/reproduce.py) | The project index matches the folders. Each temporary build reproduces its CSV and JSON inventory, the service dashboard HTML in case 03 and the generated SQL in case 18. Case 06 uses its archived Minitab measurements as a reference. |
| [Comparison tests](tests/test_reproduce.py) | Table headers, row widths, integer amounts and JSON types must match. Decimal measurements allow an absolute difference of 0.000000001. |
| [Cross-checks](tests/test_case_links.py) | The three Power BI models match their source CSVs row by row. The next-day forecast uses the paired averages from the dispatch study, rounded to cents. |
| [Staffing ties](tests/test_staffing.py) | Case 07 accepts different optimal staff assignments only after independently checking feasibility, pay, overtime, agency use and the solver bound for both rosters. Manual assignments remain fixed. |
| [Decision checks](tests/test_decisions.py) | Independent calculations recover campaign returns, delivery coverage, bookings, policy value and buffer overflow risk in studies 26–30. Symmetry contrasts check every fitted response and cost in study 39. |

The automated checks cover data and selected generated files. Review chart layouts, report filters and DAX calculations separately. Instructions for native checks in Minitab, Spark, Tableau Hyper and Power BI are in the relevant project folders. To regenerate shared assets after changing an input, use [the charts](tools/figures.py), [Power BI builder](tools/build_reports.py) and [Spark notebook builder](tools/build_spark_notebook.py).

All data generators run locally. All monetary amounts are illustrative USD. Each study states what would require further evidence before an operational rollout.
