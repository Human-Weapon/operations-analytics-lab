# Can a shop promise 90% on-time production after the order mix changes?

**Weighted conformal prediction · Synthetic custom orders · 5,000 held-out quotes**

Pilot separate production buffers for each product family if oversize reliability matters. In this test the oversize on-time rate rose from **81.74% with mix weighting to 90.03% with separate buffers**. That required quoting 7.60 more hours on average for those orders. The shop would need to test whether customers accept the longer promise.

![On-time shares by family and overall after changing the mix and after a production slowdown](results/decision.png)

## What the shop would quote

| Calibration method | All orders on time | Oversize on time | Mean promise, all orders | Mean hours late per order |
|---|---:|---:|---:|---:|
| One pooled buffer | 77.54% | 70.26% | 46.52 h | 2.24 h |
| Weighted to the new mix | 88.68% | 81.74% | 52.62 h | 1.23 h |
| Separate by family | 88.64% | 90.03% | 54.15 h | 0.83 h |

No method reached 90% overall in this particular test. Hours late count zero for early jobs. The [order ledger](results/promises.csv) includes all three frozen promises and both observed and stressed durations.

## Why average coverage can hide failures

The [orders](results/orders.csv) use seed 27027. Standard, custom and oversize shares change from 70/20/10 to 20/30/50 percent. Jobs have 1–12 lots. Each has a family-specific base time, 1.1 hours per lot and a positive gamma disturbance with shape 2 and scale 1.5, 4 or 10 hours. Oversize jobs have more variable completion times.

Fit family intercepts and a common slope by least squares on 1,800 jobs. On 1,500 independent calibration jobs, compute each signed residual as actual time minus prediction. Add the 90th percentile of this distribution to the next fitted duration, including the next job's unknown residual at positive infinity.

- **Pooled** gives every job equal weight.
- **Weighted** uses the target share divided by the source share. Multiplying by 14 gives integer weights of 4, 21 and 70. The future job contributes its own family weight at infinity. With known ratios, positive source support and unchanged conditional production times, this targets marginal coverage across the new mix. [Weighted conformal prediction, Corollary 1](https://papers.nips.cc/paper/2019/file/8fb21ee7a2207526da55a679f0332de2-Paper.pdf).
- **By family** uses only calibration jobs in the same family. Its coverage relies on exchangeability within each family. The 143 oversize calibration jobs yielded a [17.76-hour buffer](results/limits.csv).

Across [200 new calibration and test samples](results/replications.csv) with the fitted model fixed, weighted coverage averaged **90.03% overall and 83.01% for oversize**. Family calibration averaged 90.08% for oversize orders. These are repeated-sampling results. A single calibration sample can miss the target.

## Failure tests and limits

Adding six production hours to every oversize test job cuts its family-calibrated coverage to **83.57%**. The [stress test](results/coverage.csv) holds quotes fixed. Recalibrate after a process change. Use manual review for an unseen family or a bound at infinity. The script checks the quantiles by replicating integer-weighted observations, tests tiny samples and includes an unsupported family. It assumes independent jobs, continuous hours and known mix ratios. Shared queues, weekends, cancellations and the effect of quote length on demand are outside this simulation.

## Reproduce

From this directory, run with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```
