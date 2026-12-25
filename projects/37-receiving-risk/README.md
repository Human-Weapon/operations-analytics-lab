# Can receiving inspect fewer units without relaxing two risk limits?

**Finite lots · Exact operating curves · Double sampling · Imperfect detection**

Pilot the two-stage plan only after confirming detection performance. Under perfect inspection, it requires **44.51 checks per lot on average**, compared with 62 for the smallest feasible single sample. With only 90% sensitivity, the simulated chance of accepting a poor lot rises to **13.87%**, above the 10% ceiling.

![Acceptance probabilities and expected inspection counts across defect levels](results/decision.png)

## A fixed decision before sampling

Every synthetic lot contains 400 units. Draw a simple random sample without replacement. Inspect 30 units first. Accept immediately for zero defects and reject for three or more. For one or two, inspect 45 further units and accept only if the combined count is at most two. Reserve capacity for **75** checks even though the expected workload is smaller.

| Policy | Pass with 4 defects | Pass with 32 defects | Expected checks at 4 | Expected checks at 32 |
|---|---:|---:|---:|---:|
| Single, 62 units, allow 2 | 98.73% | 9.79% | 62.00 | 62.00 |
| Two stages | 98.25% | 9.69% | 42.03 | 51.95 |

The fictional contract requires at least 95% acceptance at four defects and at most 10% at 32. Passing a lot leaves uncertainty about its individual units. The planning mix puts 75% weight on the first quality point and 25% on the second. Costs are proportional to checks. The plan excludes delay penalties and fixed setup time.

## Search and adversarial checks

1. Apply the [NIST double sampling rule](https://www.itl.nist.gov/div898/handbook/pmc/section2/pmc24.htm) with finite-population probabilities. Conditional on observing x defects in n units, the remaining population has 400 − n units and D − x defects. Sum the immediate acceptance probability and the continuation paths that pass the second test.
2. For each single-sample size, use the lowest threshold that meets the good-lot bound and stop at the first feasible size. For double sampling, enumerate stage sizes 10 through 70 by fives, final limits 1 through 6 and early limits from zero to one below the final limit. Reject immediately above the final limit. Rank the [459 feasible plans](results/candidates.csv) by expected workload. The winner is optimal only on this grid. [Policy comparison](results/policies.csv) · [Alternative planning mixes](results/mix.csv).
3. Recompute the [401 lot compositions per policy](results/operating_curve.csv) with integer combinations. Assert monotonic acceptance, endpoints and expected sample size bounds. Separately simulate [80,000 lots per detection scenario](results/detection.csv) with independent misses, no false positives and seed 37121. At perfect detection, verify agreement with the exact pass rates within five Monte Carlo standard errors.

## How accurate must detection be?

Suppose each defective unit is independently detectable with probability s. The count detectable in a lot with D defects is binomial with parameters D and s. Weight the finite-lot acceptance curve by that distribution. This exact mixture gives 13.71% acceptance at 90% sensitivity, within two simulation standard errors of 13.87%.

At eight decimal places, **0.99101149** is the [lowest detection sensitivity](results/gate.csv) that meets both limits. The next lower value, 0.99101148, puts acceptance of a 32-defect lot just over 10%. The program rounds the required sensitivity up and recalculates both acceptance probabilities at the published value. This precision describes the model boundary. A pilot would need evidence that detection clears it despite measurement uncertainty. Correlated misses or false positives would require a different model.

Run `python -m pip install -r requirements.txt` followed by `python run.py` in this folder. See [implementation](run.py) and [operating characteristics](https://www.itl.nist.gov/div898/handbook/pmc/section2/pmc243.htm).
