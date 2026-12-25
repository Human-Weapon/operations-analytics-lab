# Why did on-time delivery fall when every route type improved?

**Supervisory analytics · Simpson’s paradox · Four fictional depots · Python and Power BI**

On-time delivery fell from **91.15% to 88.28%** even though all 12 depot and route combinations improved. Remote routes grew from 12.0% to 34.5% of dispatches and had the lowest on-time rate in both periods. With the original mix, the second period would have scored **93.47%**.

For the next service review, keep the observed rate on the customer scorecard and show the fixed-mix rate alongside it. Investigate capacity and delivery promises on remote routes first. They account for **11,521 of 16,156 late dispatches** in the second period. All figures come from a synthetic case.

![On-time delivery rose on Urban, Regional and Remote routes. A shift toward Remote routes lowered the aggregate rate.](results/decision.png)

## Compare the same work

Each dispatch has one depot, one route type and a final result. Delivery by the promised deadline counts as on time. Every dispatch enters the denominator once. P1 covers January 1 to December 29, 2024. P2 covers December 30, 2024 to December 28, 2025. Each period contains 52 complete weeks.

| Route | P1 on time / dispatches | P2 on time / dispatches | P1 rate | P2 rate | Change in percentage points |
|---|---:|---:|---:|---:|---:|
| Urban | 70,775 / 73,751 | 48,703 / 49,919 | 95.96% | 97.56% | +1.60 |
| Regional | 25,857 / 29,152 | 36,955 / 40,374 | 88.70% | 91.53% | +2.83 |
| Remote | 10,005 / 14,083 | 36,063 / 47,584 | 71.04% | 75.79% | +4.74 |
| **Network** | **106,637 / 116,986** | **121,721 / 137,877** | **91.15%** | **88.28%** | **−2.87** |

This reversal illustrates Simpson’s paradox. The network rate is the total number on time divided by total dispatches. A larger share of work on less punctual routes can outweigh improvements on every route. All changes use unrounded rates.

## Reconcile the decline

For each depot and route pair, let `w1` and `w2` be its fractions of all dispatches and `r1` and `r2` its on-time fractions. Multiply each second-period rate by the corresponding initial share and sum across pairs. The resulting standardized rate is `S2 = Σ(w1 × r2)`.

| Component | Calculation in percentage points | Estimate | Paired 95% interval |
|---|---|---:|---:|
| Rate changes at the initial mix | 100 × Σ[w1 × (r2 − r1)] | +2.32 | +2.02 to +2.63 |
| Mix changes at the new rates | 100 × Σ[(w2 − w1) × r2] | −5.19 | −5.42 to −4.96 |
| **Observed change** | **Sum of both components** | **−2.87** | **−3.24 to −2.50** |

The order assigns the interaction between changing shares and rates to the mix component. The script reconciles the identity exactly with fractions. Individual [cell contributions](results/cell_effects.csv) add up at network weights. A larger group can contribute more on-time deliveries to the network even when its own rate is low. Interpret the mix component across all groups together.

## Explore in Power BI

Download the complete project folder, open [Delivery.pbip](powerbi/Delivery.pbip) in Power BI Desktop and refresh the report. The model embeds the [12 rows of counts](results/service_mix.csv).

1. Select the **Birch** depot bar. The observed rate fell 4.61 percentage points while the rate at Birch’s original route mix rose 2.47 points.
2. Clear that selection and select the **Remote** route bar. Its observed improvement was 4.74 points. Holding the original depot mix within Remote fixed gives a 5.08-point improvement.

The measures recompute P1 weights within the current selection. Changes use percentage points. If a selected pair has a nonpositive dispatch count in either period, standardization and both effects are blank. [Network, depot and route checks](results/summary.csv)

## Uncertainty and limitations

The generator uses seed 17051. It draws weekly dispatch counts from Poisson distributions and on-time counts from binomial distributions. It increases remote demand and improves the underlying on-time probabilities in P2. Corresponding trading weeks share workload and service shocks across periods. Different week pairs are independent by design.

The [bootstrap intervals](results/intervals.csv) use 5,000 draws with seed 17052. Each draw samples 52 matched week pairs with replacement, keeping every depot and route together. The calculation rebuilds counts, weights and rates for every draw and reports the 2.5th and 97.5th percentiles. Interval endpoints for the components need not sum to the endpoints for the total. These intervals describe variation under the generator. The comparison cannot identify the cause of a late delivery or measure the effect of a staffing change.

## Reproduce

Run from this folder with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```

[The script](run.py) regenerates the [624 matched weekly records](results/weekly.csv), four additional CSV tables and the figure. It rejects duplicate or missing rows, overlapping dates, fractional counts, impossible numerators and missing coverage. In this simulation every pair must have positive dispatch counts in both periods every week. A test with positive network totals but no shared pairs confirms that the program rejects an unsupported comparison. Separate checks isolate pure mix changes, unchanged rates and a shift from zero to perfect service.
