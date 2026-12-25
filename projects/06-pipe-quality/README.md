# Pipe diameter quality | A precision check missed a 24 µm bias

**Synthetic case study · Minitab 22.1 and Python**

All dimensions, readings, operators, limits and decision rules are fictional. The generator builds every observation from a fixed seed.

**Decision.** In this simulation, keep the common gage correction, investigate the shift beginning at hour 36 and test a centering adjustment on a fresh run. The corrected baseline averaged 50.0345 mm against a 50.000 mm target. Its estimated Cpk of **1.278** fell short of the case goal of 1.33. The 95% interval spans that goal, so this sample does not establish that the process can consistently meet it.

![Reference bias before and after correction, with production mean and standard deviation charts](results/study.png)

## What the evidence says

| Decision point | Finding | Implication |
|---|---|---|
| Can the gage distinguish different pieces? | Gage R&R was **8.67%** of study variation and **5.24%** of the tolerance width, with **16** distinct categories. | The simulated precision thresholds passed. Operator × part interaction accounted for about 43% of gage variance, so seating technique warrants a follow-up. |
| Is the reported diameter accurate? | All 12 initial mean-bias intervals were outside the ±8 µm band. A common offset estimate of **+23.92 µm** recovered the injected +24 µm bias. | Subtract the estimate. All 12 intervals on independent holdout readings then fit inside the band. |
| Is the corrected baseline stable enough to summarize? | The first 32 hourly subgroups produced zero three-sigma signals. The corrected readings gave a Shapiro–Wilk p-value of 0.302. | Estimate baseline capability under the simulated normal model and freeze the control limits. |
| What happens when the process changes? | A simulated +120 µm mean shift started at subgroup 36. The first mean-chart signal appeared at 36 and all nine shifted subgroups signaled. | The monitoring window is excluded from capability. The study reports no single capability index across the change. |

See the [reference intervals](results/bias.csv), [hourly chart data](results/chart.csv) and [numerical audit](results/summary.json).

### Is the alarm sensitive enough?

The large shift was easy to catch. A smaller shift was much harder. In 20,000 independent subgroups of five at each scenario, the chart signaled on **1.36%** of unshifted subgroups, **14.11%** at +30 µm, **65.24%** at +60 µm and **99.97%** at +120 µm. These are simulated one-subgroup alarm rates for the frozen limits. They condition on the fitted baseline and the chosen correction. The same simulated noise is reused across scenarios for comparison. [Monte Carlo results and Wilson intervals](results/sensitivity.csv)

The next experiment would compare the current chart with an EWMA chart at a matched false-alarm rate. I would use a fresh simulation seed to compare detection delay for small sustained changes.

## Study design

1. **Precision.** The [crossed study](data/crossed.csv) has 15 parts, four operators and three randomized rounds per operator, for 180 readings. A balanced two-way random-effects ANOVA separates part, operator, part × operator and repeatability variance. The interaction test uses the within-cell error denominator. Its p-value was below 0.001, retaining the interaction. The program checks the sum-of-squares decomposition and confirms that subtracting one constant leaves the Gage R&R variance unchanged.
2. **Bias.** Three idealized standards span 49.850 to 50.150 mm. Each operator measures each standard 25 times per phase. Estimate one common correction on 300 initial readings and freeze it for 300 fresh readings. For each phase, construct 12 two-sided Student t intervals with a Bonferroni adjustment for 95% family coverage. Each interval must lie entirely within ±8 µm. The [standards file](data/standards.csv) contains raw readings and the amount to subtract. In the figure, operators 1 through 4 appear from top to bottom within each reference.
3. **Stability.** The [production series](data/production.csv) contains 44 hourly groups of five distinct pieces. Each group has one simulated operator, with operators rotating by hour. The baseline defines three-sigma X-bar and S limits using the average subgroup standard deviation and the c4 correction. The last 12 subgroups are reserved for monitoring. The orange band marks that window. A signal on either chart triggers review.
4. **Capability.** The fictional specification is 49.800 to 50.200 mm. The baseline requires at most 10% Gage R&R by both denominators, at least five categories, passing holdout intervals, no baseline signals and a normality screen at 0.05. Cp and Cpk use the square root of the pooled within-subgroup sample variance. Pp and Ppk use the overall sample standard deviation. Bootstrap intervals use 4,000 resamples of whole baseline subgroups with replacement.

| Corrected baseline | Point estimate | 95% bootstrap interval |
|---|---:|---:|
| Cp | 1.544 | 1.386–1.751 |
| Cpk | 1.278 | 1.146–1.446 |
| Pp | 1.558 | 1.411–1.760 |
| Ppk | 1.290 | 1.171–1.444 |

The gap between Cp and Cpk reflects centering. At the same estimated within-group spread, exact centering would raise the projected Cpk to Cp. A new simulated run would have to verify that the spread holds.

**Limits of inference.** The case assumes perfectly known standards, fixed seating on the reference fixtures, a shared additive offset and independent Gaussian part errors. The holdout validates the frozen adjustment only at the three reference levels. Capability includes residual gage error. Bootstrap intervals condition on the correction and approximate exchangeability of subgroups. Four operators and one baseline limit generalization. The thresholds belong to this exercise.

## Reproduce the analysis

Run from this project directory in a clean Python 3.13 environment.

```bash
python -m pip install -r requirements.txt
python run.py --verify
```

The script uses seed 651806 and separate streams for the crossed design, standards, production, bootstrap and sensitivity analysis. It rebuilds the CSVs, summary and chart and compares eight metrics with [the archived Minitab export](results/minitab.csv). The relative tolerance is 1e-7 and absolute tolerance is 1e-12. All eight comparisons passed. Running without the flag skips the native comparison.

### Native evidence

Minitab 22.1 produced the [crossed ANOVA and variance table](results/minitab-anova.txt), [components of variation](results/minitab-grr.png) and [normal capability report](results/minitab-capability.png). The native labels follow the installed Spanish locale. The English findings above summarize those outputs. The crossed analysis uses the original readings. The capability report uses only the 160 corrected baseline readings.

To regenerate the native files on Windows with licensed Minitab 22 and PowerShell 7, run the following after generating the data. The script checks each imported column against its source CSV. It exports only the selected native tables, charts and metrics.

```powershell
pwsh -NoProfile -File ./minitab.ps1
python run.py --verify
```

The commands use the crossed Gage R&R and normal capability procedures documented in the [Minitab Session Commands manual](https://support.minitab.com/en-us/minitab/media/pdfs/notranslate/session_commands.pdf).
