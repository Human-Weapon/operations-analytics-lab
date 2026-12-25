# Operations & Data Analytics Lab

**20 reproducible case studies in continuous improvement, operations research and data engineering.** Every business, device, worker, price and observation is simulated. The numbers below describe model outcomes under stated assumptions.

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

The automated checks cover data and selected generated files. Review chart layouts, report filters and DAX calculations separately. Instructions for native checks in Minitab, Spark, Tableau Hyper and Power BI are in the relevant project folders. To regenerate shared assets after changing an input, use [the charts](tools/figures.py), [Power BI builder](tools/build_reports.py) and [Spark notebook builder](tools/build_spark_notebook.py).

All data generators run locally. All monetary amounts are illustrative USD. Each study states what would require further evidence before an operational rollout.
