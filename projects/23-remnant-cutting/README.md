# Can opening another bar today reduce total material cost?

**Cutting stock · Two-stage optimization · Exact packing checks**

Open **four 6,100 mm bars** for today’s nine pieces and reserve two rack positions for remnants of **5,100 and 2,400 mm**. Under six synthetic follow-up orders, this cuts expected cost from **$507.84 to $480.64** and average discarded trim from 6,425 to 3,680 mm across both orders. The first order alone fits on three bars.

![Cut pattern for four bars with the two saved lengths and the financial outcome for each possible second order](results/decision.png)

## The break-even point

Scenarios A and C save a full bar across the two orders. The other four use the same number of bars as the three-bar starting plan. Each new bar costs $96 and each saved piece incurs $3 handling plus $5 for storage. With a 45% combined probability of A or C, expected savings are `0.45 × $96 − 2 × $8 = $27.20`. The extra storage pays off against no storage above **16.67%** combined probability, or below **$21.60** per offcut at the original probabilities.

| First-order strategy | Saved lengths, mm | Expected cost | Shifted order mix |
|---|---|---:|---:|
| Fewest bars with no storage | None | $507.84 | $484.80 |
| Best fit, longest pieces first | 1,400 | $515.84 | $492.80 |
| Plan for rounded average quantities | None | $507.84 | $484.80 |
| Plan for the six possible orders | 5,100 and 2,400 | $480.64 | $488.32 |

A counterexample changes the recommendation. When A and C together have only 13% probability, the fixed two-offcut plan loses $3.52 against no storage. Reoptimizing selects three bars and an empty rack. A single rack position also has zero value under the original mix. [Order definitions](results/orders.csv) · [Cost comparison](results/summary.csv) · [Rack and fee sensitivity](results/sensitivity.csv)

## Formulation and verification

Every piece consumes its finished length plus 3 mm of saw loss. Overproduction and joining offcuts are forbidden. Before seeing the second order, choose exact patterns for the first order and keep at most three distinct physical offcuts. Identical lengths are interchangeable. For a given inventory of lengths, a plan buying fewer first-stage bars dominates. The algorithm enumerates 634 resulting inventories, including empty storage.

For every inventory and possible second order, a memoized recursion assigns patterns to the stored lengths, then opens as few fresh bars as possible. The objective is `96 × (bars today + expected fresh bars later) + 8 × stored pieces` in USD. Equal objectives favor fewer rack positions and then fewer bars today. All strategies receive the same optimal second-stage treatment.

An independent item-by-item packing search verifies all **3,804 second-stage minima**. The [cut ledger](results/cuts.csv) tracks each remnant back to one first-order bar. The [material audit](results/outcomes.csv) checks that purchased length equals finished pieces, saw loss and discarded trim. Separate tests cover a remnant exactly long enough and one millimeter short.

These are exact expectations for a small constructed distribution. There is no resale value, setup charge, quality variation or third order. Real decisions need local handling costs and order probabilities. The research motivation comes from work on uncertain demand and reusable cutting stock. [Cherri et al., European Journal of Operational Research](https://repositorio.unesp.br/entities/publication/d194407d-da08-48d3-90e0-b52491a3c1a1/full)

## Reproduce

Run the [source](run.py) in this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```
