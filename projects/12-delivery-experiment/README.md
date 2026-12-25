# Do delivery reminders pay for themselves?

**Synthetic experiment · Matched-pair randomization · Python**

Hold the rollout. In this trial, reminders reduced the failed delivery rate by **1.16 percentage points**. The estimated net value is **$32.67 per 1,000 deliveries**, with a 95% interval from **−$50.38 to +$115.71**. A wider test would improve the financial decision.

![Statistical detection and financial approval across five effects](results/decision.png)

## Design

A route has 200 deliveries. Form 60 pairs with similar underlying failure risk and assign one route per pair to receive reminders. Across 24,000 deliveries, the 60 paired differences are the independent observations. Each pair contributes equal weight. A separate simulation for a 1.8-point reduction gives an approximate minimum of 31 pairs for 80% power at a two-sided 5% level. The study uses 60 pairs. [Route outcomes](results/route_pairs.csv)

The effect is the control failure rate minus the treated rate. The paired t interval uses 59 degrees of freedom. A two-sided randomization test flips the treatment label within every pair over 24,999 Monte Carlo draws and includes the observed assignment in the denominator. Its p-value is **0.03168**. The 95% interval for the reduction is 0.12 to 2.20 percentage points.

## Business threshold

Avoiding a failed delivery is worth an assumed $8 and each notice costs $0.06. Breaking even takes a reduction of 0.75 percentage points. Approve only when the lower confidence bound clears that threshold. For a true effect of 1.8 points, 96.88% of simulated trials detect a difference, yet only 61.44% clear the approval threshold. At zero effect the two-sided false positive rate is 4.2%. [Decision summary](results/decision.csv) · [Calibration results](results/calibration.csv)

## Reproduce

Run `python -m pip install -r requirements.txt` then `python run.py`. The program repeats 2,500 trials at each of five true effects, checking coverage and mean recovery. Equal route sizes, independent pairs, no spillovers and constant treatment effects are simplifying assumptions. Cost estimates are hypothetical.
