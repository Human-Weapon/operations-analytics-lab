# Did the regional campaign pay for itself?

**Synthetic controls · 21 fictional markets · 104 prelaunch weeks and a 16-week campaign**

The featured market's estimated contribution after media spend was **+$11,872**. If two nearby comparison markets also received part of the lift, the estimate fell to **−$21,913** despite exactly the same sales in the featured market. Before renewing the campaign, verify geographic exposure and reserve uncontaminated markets for a randomized test.

![Weekly orders against a synthetic comparison and estimated contribution under spillovers](results/decision.png)

## What changed the answer?

A synthetic control is a weighted combination of comparison markets that tracks the featured market before launch. Here the first two markets carry **78.01%** of the weight. The stress test gives each of them 65% of the promoted market's incremental orders each campaign week, rounded to whole units. The analysis targets contribution from the featured market alone.

| Counterfactual | Prelaunch RMSE in weekly orders | Estimated extra orders | Net contribution |
|---|---:|---:|---:|
| Level-adjusted market average | 85.20 | 5,065.9 | $127,374 |
| Synthetic control with clean markets | 15.00 | 1,857.6 | $11,872 |
| Same weights with spillovers | 15.00 | 919.1 | −$21,913 |
| Refit without either neighbor | 40.40 | 2,825.1 | $46,704 |
| Known untreated path in the simulation | 0 | 1,849 | $11,564 |

Dropping both neighbors worsened prelaunch fit and overstated contribution. Dropping just one market at a time in the clean scenario gave $10,882 to $27,815 across 20 refits. That range describes sensitivity to donor choice. [Weights and refits](results/donors.csv) · [Decision arithmetic](results/decision.csv)

## Design and validation

1. Generate [weekly volumes](results/markets.csv) with seed 26037, common seasonality and trend, correlated local shocks and market noise. Before integer rounding, market 0 follows a mixture of markets 1–3 with weights 0.48, 0.33 and 0.19 plus independent noise. This favors a synthetic comparison by design. Inject a declining lift starting in week 105. The untreated path stays hidden during fitting.
2. Fit nonnegative weights summing to one. Minimize the mean squared gap in hundreds of orders plus λ times the sum of squared weights. The solver checks feasibility and the directional derivative toward each simplex vertex. Fit on weeks 1–78, select λ on weeks 79–104 and refit through week 104. The winning penalty was 0.0005 with a [validation RMSE of 14.77](results/validation.csv). The average baseline adds the prelaunch mean difference to an equal-weight market index.
3. Sum observed minus predicted orders in weeks 105–120. Multiply by $36 per order and subtract $55,000 of advertising. The script checks the exact reduction in estimated contribution implied by the spillover and the two exposed weights. [Weekly paths](results/paths.csv)
4. Pretend each untreated market launched on the same date, excluding market 0 and the placebo target from its controls. Repeat model selection. The featured market's post/pre RMSE ratio was 7.84, above the largest [placebo ratio](results/placebos.csv) of 2.52. Market selection was deliberate, so this comparison is descriptive.

Identification depends on stable untreated relationships, no anticipation, no other local intervention and unaffected donors. A strong historical match alone cannot verify these assumptions. The synthetic control design and spillover checks follow [methodological guidance in the Journal of Economic Literature](https://economics.mit.edu/sites/default/files/publications/jel.20191450.pdf).

## Reproduce

Run from this directory with Python 3.13 and assertions enabled. All inputs and results are generated locally.

```sh
python -m pip install -r requirements.txt
python -B run.py
```
