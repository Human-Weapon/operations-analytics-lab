# Should the depot pay for a higher charging peak?

**Fleet energy planning · Finite-horizon dynamic programming · 96 synthetic billing months**

If every scheduled truck must be ready at 05:00, pilot the **monthly plan with guaranteed readiness**. It averaged **$5,149.16 per month**, saving **$121.23** against energy-only scheduling while covering all 33,777 departures. Allowing emergency substitutes cut another $20.82 per month on this path, at the cost of 19 substitutions.

![Monthly costs for five charging policies and substitutes used across 96 simulated months](results/decision.png)

## Why a monthly decision matters

A one-night controller sees the entire charge for setting a new peak but gives no credit for using that capacity again tomorrow. It spent $2,903.65 a month on substitutes. Energy-only scheduling ignored the peak charge in planning and reached 225 kW in all 96 months. Both pay the same tariff as the other rules in the [bill comparison](results/summary.csv).

Each of 20 nights starts with eight or twelve trucks at 17:00. At 20:00 the scheduler learns the number and timing of the remaining returns, including those due at 23:00. [Five possible late manifests](results/manifests.csv) have different probabilities conditional on the early count. Each truck needs one uninterrupted three-hour block at 25 kW. Eight chargers share a 225 kW connection.

| Block start | 17:00 | 20:00 | 23:00 | 02:00 |
|---|---:|---:|---:|---:|
| Building load, kW | 50 | 25 | 0 | 25 |
| Energy price, cents/kWh | 27 | 20 | 9 | 11 |

A substitute costs $125. The incremental demand charge is $14 per kW above a starting 75 kW peak. Let `p` be the peak to date, `p′` the updated peak in kW and `d` nights remaining. For each early count choose one 17:00 action. Average the least feasible value of `energy + substitutes + 14(p′ − p) + V(d−1, p′)` over late manifests, then choose the best first action. Average over early counts to obtain `V(d,p)`, with `V(0,p)=0`. The readiness constraint excludes first actions that require any substitute in any modeled branch. The [policy](results/policy.csv) contains one first action per state.

## Checks and scope

Forward propagation of state probabilities verifies the backward solution. The guaranteed policy costs $5,170.87 in expectation under the assumed law. The smaller realized sample mean above covers independent months drawn after policy construction. A controller told all future arrivals could choose a monthly cap and optimize nights independently, giving a lower bound averaging $4,885.30. Every [simulated bill](results/bills.csv) clears that bound. The audit rechecks truck availability, site capacity, kWh and the monthly maximum from the [block ledger](results/replay.csv).

A paired bootstrap of 5,000 whole-month draws gives a 95% interval of **$97.81 to $143.65** for savings against energy-only scheduling. The guaranteed rule cost more in 24 months. Readiness applies only to the stated return scenarios and assumes working chargers, fixed energy needs and accurate updates at 20:00. The tariff and all observations are fictional. Fleet charging peaks and differing parking durations motivate the model. [NREL depot study](https://docs.nlr.gov/docs/fy24osti/88241.pdf#page=4) [NREL fleet planning report, section 4.5](https://docs.nlr.gov/docs/fy25osti/91571.pdf#page=24)

## Reproduce

Run with Python 3.13 and assertions enabled. [Source](run.py)

```sh
python -m pip install -r requirements.txt
python -B run.py
```
