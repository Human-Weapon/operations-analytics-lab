# How much inventory is a better forecast worth?

**Synthetic demand planning case · 60 SKUs · 208 weeks · Python**

A fictional distributor needs a replenishment rule for steady, seasonal and intermittent items. I tested four forecasting methods, then replayed inventory one week at a time with fixed lead times and lost sales.

**Decision.** If protecting service and minimizing the modeled cost are the priorities, use the per-SKU forecasts with a 95th-percentile error buffer. That combination delivered **98.91% fill** and the lowest combined annual holding and lost-margin cost of the four policies tested. If finance caps average stock at $70,000, the 90th-percentile alternative is the strongest eligible option here. It frees another **$18,681.96** in average stock relative to the 95th-percentile buffer, with a 0.82 percentage point reduction in fill.

![Rolling forecast errors and annual inventory costs](results/policy.png)

| Forecast and buffer percentile | Unfilled units | Unit fill | Average closing stock | Holding plus lost margin |
|---|---:|---:|---:|---:|
| Eight-week mean, 90 | 1,855 | 97.74% | $93,412.00 | $43,369.92 |
| Selected per SKU, 80 | 3,285 | 96.01% | $46,616.27 | $43,111.43 |
| Selected per SKU, 90 | 1,573 | 98.09% | $66,318.44 | $33,156.40 |
| Selected per SKU, 95 | 899 | 98.91% | $85,000.40 | $31,141.50 |

## Forecast design

The generator uses seed 913 and creates 20 items in each segment. Steady and seasonal series have modest growth. Intermittent demand combines a random occurrence with a positive batch size. All prices and volumes are simulated.

1. Compare the trailing eight-week mean, the matching period last year, Croston with the Syntetos–Boylan correction, and a two-year seasonal blend adjusted for recent growth.
2. For each SKU, select the minimum mean absolute error over 38 rolling origins, weeks 104–141, with week zero as the first week. The three-week demand window covers two weeks of lead time and one review interval. Calibrate each buffer from that model's past actual demand minus its forecasts, floored at zero.
3. Freeze model choices and buffers, warm up the inventory ledger in weeks 144–155 and evaluate inventory in weeks 156–207. At each review the selected model updates using available history. The forecast test includes only the 50 origins with all three future weeks observed.
4. Compare the sum of absolute forecast errors divided by total actual demand (WAPE). Selecting a model per SKU reduced aggregate WAPE from **24.662% to 14.960%** against the mean baseline. Intermittent items remained difficult at **89.118%**. Croston alone scored 85.523% on that segment. A longer calibration period would help test whether the extra complexity of SKU-level selection pays off for sparse items.

## Inventory economics and controls

Each review receives due orders, subtracts stock and pipeline quantities from the target, rounds up to whole units and places a replenishment order. Demand consumes available stock. Unfilled units become lost sales. Charge 0.5% of closing stock value weekly and 20% of purchase cost per lost unit. The cost metric excludes acquisition costs, order fees and terminal stock adjustments. The percentile labels describe error buffers, while fill is measured from units delivered.

The program audits inventory balances for each SKU and week. A sentinel test replaces the entire holdout with extremely high demand and verifies unchanged calibration and first-origin predictions. The 52-week results above describe the original simulated path.

## Independent validation across 20 new demand paths

The 95th-percentile rule had the lowest combined cost in **20 of 20** additional paths. Against the eight-week baseline it saved a modeled **$11,708.85 per year on average**, with a paired 95% bootstrap interval of **$10,528.68 to $12,984.74**. The stock constraint changes the recommendation. The same rule held average stock under the illustrative $70,000 cap in just **4 of 20** paths. The 90th-percentile rule met the cap in 18 and lowered costs against baseline in all 20. If the cap is binding, test a separate budget constraint before committing to either policy.

| Fixed rule | Mean WAPE | Mean unit fill | Mean stock | Mean annual cost | Paths within cap |
|---|---:|---:|---:|---:|---:|
| Eight-week mean, 90 | 24.972% | 98.091% | $100,692.02 | $41,858.86 | 0 / 20 |
| Selected per SKU, 80 | 14.913% | 95.957% | $45,932.48 | $43,924.19 | 20 / 20 |
| Selected per SKU, 90 | 14.913% | 97.856% | $63,425.63 | $33,554.27 | 18 / 20 |
| Selected per SKU, 95 | 14.913% | 98.858% | $81,047.46 | $30,150.02 | 4 / 20 |

The optional [validation runner](validate.py) generates 20 new product mixes, prices and demand paths using seeds 21000 through 21019. Each path contains 60 SKUs and 208 weeks. The model candidates, selection rule, buffer percentiles, cost rates and two-week lead time stay fixed. Each path fits its own SKU choices and buffers using only data available before week 144. Weekly forecasts update from prior observations. The last 52 weeks evaluate each rule on identical demand within a path. The three selected rules share the same forecasts, which explains their identical WAPE.

The runner independently reconstructs cost and unit fill from each of 80 weekly ledgers. It estimates uncertainty by resampling complete paths in 5,000 paired bootstrap draws with seed 571. Savings use unrounded differences between path costs in cents. The intervals quantify variation under this specific synthetic generator. Demand regime changes, lead-time disruptions and correlated shortages remain outside the experiment.

[Validation summary](results/fresh_summary.csv) · [All 80 policy runs](results/fresh_paths.csv)

## Reproduce and inspect

Run from this folder with Python 3.13.

```sh
python -m pip install -r requirements.txt
python run.py
python -B validate.py
```

[Source](run.py) · [Weekly demand](results/demand.csv) · [SKU choices and costs](results/selection.csv) · [Forecast metrics by segment](results/forecast.csv) · [Policy totals](results/policy.csv) · [Weekly ledger](results/weekly.csv)
