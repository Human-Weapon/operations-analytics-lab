# How much capacity should a producer reserve for open quotes?

**Competing risks · Right-censored histories · 2,109 simulated quotes open at day seven**

Use **870 slots** as a central forecast. If the team can tolerate a shortage in only 5% of modeled planning cycles, reserve access to **49 more**. Across 4,000 predictive draws this reduced the shortage frequency from 50.43% to 4.88%, while expected idle capacity rose from 11.70 to 49.09 slots. The independent test cohort eventually used 855 slots. [Reserve trade-off](results/reserves.csv)

![Estimated quote states and capacity forecasts for three treatments of pending and canceled quotes](results/decision.png)

## The cost of confusing cancellation with incomplete observation

A cancellation closes a quote permanently. An open quote at data collection still has a chance to convert. The target is the probability of acceptance on days 8–30 conditional on being open through day 7, separately for repeat and custom work.

| Training treatment | Forecast slots | Difference from actual | Test Brier score |
|---|---:|---:|---:|
| Treat remaining pending quotes as losses | 673 | −182 | 0.2449 |
| Censor cancellations in a single-event survival model | 1,175 | +320 | 0.2664 |
| Model acceptance and cancellation together | 870 | +15 | 0.2373 |
| Use the generator's known daily probabilities | 859 | +4 | 0.2373 |

The Brier score is mean squared probability error. For custom work, censoring cancellations implies 57.37% acceptance versus 35.99% with both outcomes modeled. The generator gives 35.64%. [Class forecasts](results/forecasts.csv) · [Capacity totals](results/capacity.csv)

## Estimation

Seed 28031 creates 4,200 historical quotes per class. Every day an open quote can convert, cancel or stay open. Daily probabilities depend on class and age. Independent observation limits are drawn uniformly from days 1–42 and capped at 30. Events on the cutoff date count before censoring. The [history](results/history.csv) shows only observed states. The [test file](results/open_at_seven.csv) follows a new cohort through day 30.

Let n, a and c denote the daily risk set, acceptances and cancellations. Starting with all quotes open, add the previous open probability times a/n to cumulative acceptance F. Multiply the previous open probability S by 1 − (a + c)/n. Then the conditional forecast is **[F(30) − F(7)] / S(7)**. The [daily curves](results/curves.csv) implement the [Aalen–Johansen estimator](https://www.jstor.org/stable/4615704) for mutually exclusive events. The script checks probability conservation, a backward recursion, exact cutoff ties and agreement with observed fractions when follow-up is complete.

## How the forecast can fail

The [predictive draws](results/draws.csv) use seed 28032. Resample historical quotes within each class by their final observed day and state, refit the acceptance probabilities, then draw future bookings at the fixed open cohort sizes. Compare the rounded mean forecast with the empirical 95th percentile. These scenarios assume independent quotes, one slot per acceptance and stable conversion behavior.

Deliberately ending follow-up by day eight for a random 65% of future post-day-seven wins reduces the competing-risk forecast to **467**. That stress test uses hidden outcomes only to create biased observation. Check why quotes disappear before using these figures to commit capacity. Shared demand shocks, reopened quotes, unequal workloads and idle-slot costs need separate modeling.

## Reproduce

From this directory, use Python 3.13 with assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```
