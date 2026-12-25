# How much rail capacity should a grain shipper reserve?

**Freight resilience · Two-stage stochastic programming · Multi-cut Benders decomposition**

Reserve **three blocks at terminal A and four at B** under the base model. Over 360 unseen synthetic weeks this plan cost $268,006 per week, **$19,804 less** than planning with average supply and river capacity. The seven-block plan actually cost more in 237 weeks. Large savings during low water outweighed routine reservation fees.

![Weekly costs by water condition and break-even frequency for reserving an eighth rail block](results/decision.png)

## Price the exposure

| Weekly reservation | Normal water | Low water | Overall mean | 95th percentile |
|---|---:|---:|---:|---:|
| None | $221,753 | $549,262 | $315,457 | $670,093 |
| Mean inputs, 0 + 2 | $208,195 | $486,462 | $287,810 | $607,293 |
| Scenario plan, 3 + 4 | $237,174 | $344,937 | $268,006 | $440,693 |
| Full allocation, 4 + 4 | $244,574 | $333,656 | $270,062 | $408,358 |

The eighth block costs $7,400 extra in normal weeks and saves $11,281 in low-water weeks on average. Holding these conditional costs fixed gives a [break-even frequency](results/threshold.csv) of **39.6%** for the two plans. In a separate 360-week stress sample with a 55% chance of low water, the eight-block plan saved $3,906 per week against seven. Check the local seasonal outlook before signing. [Results by regime](results/summary.csv)

## How the decision works

Two inland origins ship interchangeable grain to one market. One block covers 1,000 short tons. Before the week starts, choose up to six blocks per terminal and eight overall. Weekly reservation fees are $7,400 at A and $6,600 at B. Once volumes and river capacity are known, route every ton subject to shared barge and rail limits. Road is an unlimited fallback.

| USD per short ton | River | Rail A | Rail B | Emergency road |
|---|---:|---:|---:|---:|
| Origin A | 14 | 27 | 39 | 69 |
| Origin B | 17 | 41 | 25 | 63 |

The objective is reservation fees plus average least-cost freight across 40 [design weeks](results/weeks.csv). A common harvest shock links the two origins. Base scenarios have a 25% chance of low water. The master problem searches 39 integer combinations with a separate routing cost estimate for each scenario. Dual solutions to the continuous routing problems provide lower bounds of the form `u × supply + v × capacity`, where the capacity prices are nonpositive. Each iteration adds one bound per week. The lower and upper bounds [met in five iterations](results/benders.csv).

An independent primal mixed-integer model confirms the design objective. Further checks compare every test week’s [primal routing plan](results/routing.csv) with its dual valuation and verify tonnage and capacity. Selecting the best contract with advance knowledge of each week gives a lower bound of $232,923 on the test mean. [All designs](results/alternatives.csv)

## Limits and reproduction

The 95% [paired bootstrap interval](results/comparisons.csv) for savings against the mean-input decision is **$11,525 to $28,269** from 4,000 resamples of whole test weeks. It conditions on the selected design and assumes independent weeks. All quantities and prices are simulated. Prolonged drought, queues, shared road constraints and multiyear contracts could shift the recommendation.

Low water can constrain grain barge capacity. [USDA grain transport report, page 4](https://www.ams.usda.gov/sites/default/files/media/GTR09252025.pdf#page=4) The approach draws on research into uncertain waterway depth and stochastic inland port planning. [Waterway network study](https://arxiv.org/abs/2101.10120) [Benders port planning study](https://arxiv.org/abs/2208.05550)

Run the [model](run.py) here with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```
