# When should tomorrow’s shift include a third packer?

**Demand forecasting · Six synthetic warehouses · One day ahead · 52 test weeks**

Under the simulated costs, authorize the extra shift when the calibrated probability of a surge exceeds **16.45%** (rounded). Compared with a 50% cutoff on the same forecasts, this rule covered **211 more peaks** and staffed **591 more ordinary days**. That trade saved a modeled **$65,177.78** across 2,184 site-days. Coverage means booking a third packer for a peak day. This study prices those decisions using average costs from the dispatch simulation.

![Forecast calibration by decile and paired savings intervals against five staffing rules](results/decision.png)

## Pricing a wrong decision

The [dispatch simulation](../01-dispatch/) found that adding a third packer saved an average **$688.82** on a surge day and cost **$135.64** extra on a normal day. Both figures already include the staffing and service effects. This study fixes those rounded [scenario averages](../01-dispatch/results/policies.csv) as assumptions in cents. It runs independently of the other cases.

For surge probability `p`, the expected advantage of adding the packer is `688.82 × p − 135.64 × (1 − p)` in USD. The cutoff is `135.64 / (688.82 + 135.64)`. The script uses the full ratio and keeps two packers at equality. Every site can book its own extra worker at the prior close.

| Rule | Extra shifts | Peaks covered | Peaks missed | Normal days staffed with three | Savings vs. never adding |
|---|---:|---:|---:|---:|---:|
| Never add | 0 | 0 | 460 | 0 | $0.00 |
| Always add | 2,184 | 460 | 0 | 1,724 | $83,013.84 |
| Site and weekday rate, economic cutoff | 832 | 243 | 217 | 589 | $87,491.30 |
| Raw forecast, economic cutoff | 678 | 308 | 152 | 370 | $161,969.76 |
| Calibrated forecast, 50% cutoff | 239 | 164 | 296 | 75 | $102,793.48 |
| **Calibrated forecast, economic cutoff** | **1,041** | **375** | **85** | **666** | **$167,971.26** |

[Policy totals and losses versus perfect information](results/policies.csv) · [Daily forecasts, decisions and savings](results/decisions.csv)

## What was known at the decision time?

The rolling evaluation follows the [demand and inventory study](../05-demand-inventory/). Here each forecast targets a binary demand scenario. A peak means the simulated regime with **400 expected orders** instead of 320. The generator assigns the regime and reveals it at shift end. A real operation would first need a measurable peak definition and evidence linking it to staffing costs.

The generator uses seed 16027. Site differences, annual and weekly patterns, common shocks, promotions, reservations and past surges influence the peak probability. A deliberate increase of 0.4 in the generating log odds after training tests how well a later calibration period handles a change in demand.

| Stage | Inclusive shift dates | Weeks | Use |
|---|---|---:|---|
| History | 2022-12-05 to 2023-01-01 | 4 | Initialize lag features |
| Training | 2023-01-02 to 2024-06-30 | 78 | Fit a pooled logistic regression and a separate historical rate for each site and weekday |
| Calibration | 2024-07-01 to 2024-12-29 | 26 | Fit a logistic intercept and slope on the frozen model’s log odds |
| Test | 2024-12-30 to 2025-12-28 | 52 | Score each next shift and compare all six rules on identical outcomes |

The model uses site, weekday, annual sine and cosine, planned promotion, orders already reserved at the prior close, peak indicators from one and seven days earlier, and the site's previous 28-day peak rate. The base fit applies an L2 penalty of 1 to all slopes. Test forecasts update lagged observations daily while both sets of coefficients stay fixed.

The test peak rate was **21.06%**. Mean predicted risk moved from **15.92%** raw to **22.37%** calibrated. The Brier score, the average squared probability error, fell from **0.1290 to 0.1260**. Site C’s score worsened slightly. The site-weekday baseline scored 0.1624 overall.

[Synthetic history](results/history.csv) · [Coefficients](results/model.csv) · [Accuracy by site](results/accuracy.csv) · [Reliability by forecast decile](results/reliability.csv)

## How robust is the decision?

The [paired bootstrap](results/paired_bootstrap.csv) resamples 52 Monday-to-Sunday blocks with replacement 5,000 times using seed 16028. A block keeps all six sites and all policies together. The 95% percentile interval for the gain over the 50% cutoff is **$41,329 to $89,853**. At the same economic cutoff, the gain from calibration alone was $6,001.50 with an interval of **−$5,145 to $17,983**. That comparison leaves room for a loss.

Lowering the cutoff from 50% increased modeled savings at every site. The effect of calibration varied by site. At the same economic cutoff, calibration reduced modeled savings by $457.60 at C and $29.44 at D, even though D's Brier score improved. Check each site's costs and decisions alongside its forecast accuracy.

These intervals condition on the fitted models, the simulated test path and fixed costs. They preserve dependence within a week and may miss longer runs of high demand. The simulation also assumes no shared labor limit, hiring delay or carryover backlog.

The [nine cost scenarios](results/sensitivity.csv) vary each amount independently by ±50%. With a $344.41 peak benefit and $203.46 normal-day penalty, keeping the original cutoff **lost $6,350.61** versus never adding. Recalculating the cutoff to **37.14%** reduced authorizations to 426 and saved a modeled $41,527.62. Before a pilot, check local staffing costs, the availability of advance bookings and how quickly peak labels can be observed.

## Reproduce

Run from this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```

[The script](run.py) regenerates all eight tables and the figure. It verifies each lag against the site's history, changes current and future outcomes to check for leakage, tests values just below, at and above the threshold, and reconciles the policy payoffs in cents.
