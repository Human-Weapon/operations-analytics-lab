# Can a cheaper press setting satisfy two requirements at once?

**Response surface design · Joint prediction · Independent confirmation · Synthetic label production**

Keep the current setting for incoming material of unknown quality. For stable material, evaluate a cost reduction from **$106.81 to $99.13 per run** in a limited trial. The candidate passed both quality tests in 2,442 of 2,500 independent confirmation runs. Its joint yield fell to 80.52% when incoming material shifted.

![Design grid showing candidate settings and lower bounds on joint yield](results/decision.png)

## Why optimizing averages fails

The line requires a strength index of at least 52 and a ripple index of at most 8 on the **same run**. The release rule requires a one-sided 95% lower confidence bound of 95% or higher for joint yield in a fresh confirmation sample.

| Policy | Heat, pressure | Cost per run | Stable yield | Stable lower bound | Shifted lower bound |
|---|---|---:|---:|---:|---:|
| Cheapest fitted means | −0.40, −0.20 | $94.54 | 49.52% | 47.86% | 8.49% |
| Joint margins | −0.05, −0.05 | $99.13 | 97.68% | 97.12% | 79.17% |
| Current | +0.65, −0.15 | $106.81 | 100% | 99.88% | 99.37% |

Heat and pressure are dimensionless codes on [−1, 1]. The illustrative cost in cents is 10,000 + 1,100x + 650y + 150x² rounded to the nearest cent. The $7.68 operating difference excludes rework. Using the stable sample, **$331 per failed run** would consume the estimated advantage ($7.68 divided by 58/2,500). That calculation is sensitive to the true failure rates.

## Reproducible rounding

Some fitted values are exactly halfway between two report values. For example, at heat −0.80 and pressure +0.70 the fitted ripple is 8.830311485. The eight-decimal report rounds ties to even. The script solves the six-column design as exact fractions of the recorded observations and checks both surfaces against numerical least squares. The selection rule uses unrounded predictions. Costs use integer eighths of a cent before rounding.

## Design, search and confirmation

1. Randomize 50 runs of a face-centered central composite design. Use five replicates of each corner and axial point, plus ten center runs. Fit separate full quadratic models to strength and ripple. Check the normal equations and residual correlation. [Run order](results/design.csv) · [Coefficients](results/fit.csv) · [Diagnostics](results/diagnostics.csv).
2. Search a 41 by 41 [cost grid](results/grid.csv) with 1,681 points. A mean-only test admits 929. For individual future runs, subtract a prediction margin from fitted strength and add one to fitted ripple. Each margin uses a 97.5th percentile t multiplier with 44 degrees of freedom, residual standard deviation and the square root of one plus leverage. Splitting the error budget by Bonferroni admits 390 points and requires no independence between responses. The programming formulation follows [NIST on constrained multiple responses](https://itl.nist.gov/div898/handbook/pri/section5/pri5323.htm).
3. Those bounds are pointwise and cannot certify the selected winner. Freeze the settings, generate new runs and compute separate one-sided Clopper–Pearson lower limits. [Confirmation data](results/confirmation.csv) count failures common to both metrics once. Policies share the same shocks within a scenario. Each run is independent of the others within its setting.
4. Stress the selected settings by lowering strength by 0.8 and raising ripple by 0.55. These imposed shifts test extrapolation. They are unrelated to a measured vendor or material.

Run `python -m pip install -r requirements.txt` and `python run.py` in this folder. The [code](run.py) uses seeds 39101–39103 for training and the two confirmation scenarios. The generator is quadratic with constant Gaussian noise, favorable to the model. A real trial would need lot blocking, drift checks and rework costs.
