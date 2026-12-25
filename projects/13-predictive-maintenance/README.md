# Pump reliability | A 48-hour warning policy

**Synthetic decision study · Python, NumPy and Matplotlib**

Can a maintenance planner get two full days of warning while reducing unnecessary site visits? In a held-out fleet of 32 simulated pumps, the multisensor policy flagged **74 of 104 failures** with at least 48 hours of lead time. A vibration-only rule flagged 58. The comparison uses the same dispatch cadence, cooldown and modeled costs for both policies.

![Matched failures, unmatched visits and cost for both policies](results/warning_comparison.png)

## Decision

Advance the multisensor policy to a simulated shadow trial with a weekly visit budget. At the selected threshold, only 32% of its 231 visits matched an actionable failure. The other 157 visits are the first place to investigate potential workload reductions. The modeled cost difference is **$544,500** across this test window under the assumptions below.

| Test measure | Vibration threshold | Multisensor model |
|---|---:|---:|
| Timely warnings | 58 | 74 |
| Unmatched visits | 375 | 157 |
| Missed failures | 46 | 30 |
| Recall | 55.8% | 71.2% |
| Precision | 13.4% | 32.0% |
| Modeled cost | $1,196,850 | $652,350 |

## Experiment design

1. Generate 140 days of hourly telemetry per pump. Equipment varies in baseline vibration, temperature and pressure. The generator mixes progressive wear, abrupt failures and short load disturbances. Each event resets the simulated wear level. The two later fleets introduce small vibration shifts.
2. Build [three disjoint time and equipment partitions](results/splits.csv). Train on 48 pumps, choose thresholds on another 20, then evaluate once on 32 unseen pumps from a later period. A score at midnight UTC uses only earlier observations. New pumps get five days of history before scoring. The last score leaves an entire label window.
3. Compare the trailing 12-hour vibration mean with an L2 logistic model using six sensor summaries. The model learns scaling and [coefficients](results/model.csv) on training rows only. The model uses changes from the same 12-hour window four days earlier plus 24-hour sensor variation. Both policies search validation quantiles at or above the 72nd percentile, with a zero-visit option. Ties favor fewer visits.
4. Match a visit to one subsequent failure on the same pump when **48 ≤ lead hours < 96**. A 47-hour warning is too late and a 96-hour warning is too early. A 48-hour cooldown follows every visit. Each failure gets credit once. The comparison operates on a fixed failure schedule, so a warning measures detection and a visit represents a hypothetical dispatch.
5. Charge $450 per visit, $1,200 extra per unmatched visit and $12,000 per missed failure. These are illustrative USD penalties. [Cost sensitivity](results/cost_sensitivity.csv) varies the miss penalty from $3,000 to $24,000 at the frozen thresholds. The ranking holds across those four scenarios.

The [paired bootstrap](results/paired_bootstrap.csv) resamples the 32 test pumps with replacement 4,000 times, keeping each pump's complete event history together. The central 95% interval for vibration cost minus multisensor cost is $363,000 to $752,400. It describes sampling variation within this simulated fleet, conditional on its generator, fitted model and cost rules. The simulation leaves operator response, repairs triggered by alerts, outage duration and sensor drift beyond the selected shifts for further testing.

## Reproduce and audit

From this directory, with Python 3.11 or later, install the dependencies and run the study.

```bash
python -m pip install -r requirements.txt
python run.py
```

The script regenerates all artifacts from fixed seeds and checks the four lead-time boundaries, scoring chronology, equipment separation, a truncated feature window and alert-to-failure reconciliation. Run with Python assertions enabled. To inspect the results manually, join the [alert ledger](results/alert_audit.csv) on pump ID and matched failure time to the [vibration](results/vibration_failures.csv) and [multisensor](results/multisensor_failures.csv) failure registers. Unmatched alerts have blank failure timestamps. [Test metrics](results/test_metrics.csv) include both final thresholds.

The [telemetry sample](results/sensor_window.csv) uses the same UTC schema and engineering units as the streaming project. It comes from a separate synthetic generator with wear dynamics. The full hourly history is regenerated in memory.
