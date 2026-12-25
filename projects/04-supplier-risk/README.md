# Supplier allocation under shared disruption risk

**Synthetic procurement case · One delivery window · USD**

A buyer needs 4,000 units. The decision is how many 100-unit lots to commit to each of five qualified suppliers before knowing which deliveries will arrive and pass inspection. All suppliers, failure modes, probabilities and prices are fictional.

**Decision.** With a 650-unit emergency channel and a 35% weight on tail cost, order **6 / 11 / 5 / 11 / 7 lots from A through E**. If supplier A goes offline, this plan fills all demand after buying 645 emergency units. The price-first plan leaves 1,782 units unfilled in the same scenario. In a normal cycle the diversified plan costs $9,721 more than buying by price. That premium is the key negotiation issue.

![Allocation by source and cost exposure](results/allocation.png)

| Policy | Expected total cost | Mean cost in worst 10% | Expected unfilled units | Worst unfilled |
|---|---:|---:|---:|---:|
| Price first | $124,364.22 | $264,820.40 | 267.86 | 1,782 |
| Minimum expected cost | $114,861.68 | $169,947.60 | 71.40 | 830 |
| Risk adjusted | $116,532.97 | $145,367.80 | 62.25 | 300 |

The extra $1,671.29 in expected cost relative to the cheapest **expected** policy reduces tail cost by $24,579.80. With 950 emergency units the same risk weighting favors **6 / 12 / 10 / 12 / 0**. Confirming emergency capacity could therefore change which suppliers receive orders.

## Model and audit

- Enumerate all **14,886** feasible integer vectors. Each supplier receives zero lots or an order within its minimum and capacity. Orders sum to 40 lots. The price-first benchmark fills A to capacity and sends the balance to B.
- The [six mutually exclusive scenarios](results/scenarios.csv) specify on-time accepted units per 100 ordered. Two scenarios affect more than one supplier. The buyer pays [quoted prices](results/vendors.csv) for accepted units, a fixed fee per active supplier, $49 per emergency unit and $116 per remaining shortage. Late or rejected units receive full credit.
- Minimize 65% of expected cost plus 35% of the average cost in the worst 10% of probability mass (CVaR at 90%). Split the boundary scenario to count exactly 10%. This weighting expresses a purchasing preference.
- Verify every quantity balance. Revalue the three selected plans with a separate scalar calculation. Cross-check their tail costs by minimizing the threshold plus ten times expected positive excess over that threshold.
- Reoptimize at four rescue capacities and five risk weights. The [sensitivity table](results/sensitivity.csv) records how much the original risk-adjusted plan would lose against each reoptimized objective. See the [policy totals](results/policies.csv) and [scenario ledger](results/outcomes.csv) for the arithmetic.

This model covers one cycle and one interchangeable item. Changes in qualification, inventory carryover, partial credits or emergency-channel pricing would require new scenarios. Each monetary amount is a modeled cost.

## Reproduce

Run from this directory with Python 3.13. The synthetic scenario table is fixed in [run.py](run.py). Enumeration is deterministic.

```sh
python -m pip install -r requirements.txt
python run.py
```

The script regenerates all five CSV files and the chart, then prints the policy summaries after the assertions pass.
