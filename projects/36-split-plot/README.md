# Does a warmer batch improve label adhesion enough to justify a trial?

**Restricted randomization · 12 day pairs · 384 synthetic readings · Python and Minitab**

Keep the standard setup while testing additional days. A warmer oven raised the simulated peel index by **0.687 points**, with a paired 95% interval of **0.018 to 1.356**. The plant would require at least 0.50 points to offset changeover costs, a planning assumption. The data support a positive average effect more strongly than they support that business threshold.

![Intervals and false positives for samples treated independently versus paired production days](results/decision.png)

## Which unit received the treatment?

Each day contributes two batches. A coin flip allocates the warmer setting to one of them. Each batch contains two strips in randomized speed order. Each strip yields eight readings. The design has 12 independent pairs for the oven comparison. For each day, subtract the average of the standard batch from the average of the warm batch. Analyze those twelve differences with eleven degrees of freedom. This follows the distinction between experimental units in [NIST's guidance on restricted randomization](https://itl.nist.gov/div898/handbook/pri/section5/pri55.htm).

The [readings](results/readings.csv) preserve physical batch, setting, strip order and position. Each [daily contrast](results/paired.csv) receives equal weight. The fast-strip effect averages the within-batch differences. The interaction subtracts the standard-batch speed effect from the warm-batch speed effect. Both are exploratory, with pointwise intervals. The generator adds independent normal variation at day, batch, strip and position level, a 0.68 oven effect and a −1.15 speed effect. It assumes no carryover.

## Challenge the inference

Against the [0.50-point decision threshold](results/threshold.csv), the one-sided paired test gives p = 0.276. This addresses a different question from testing zero effect.

- **Randomization check.** Under the sharp null of no oven effect, reversing a daily assignment reverses its difference. Of 4,096 possible sign assignments, [188 are at least as extreme](results/permutation.csv) in absolute sum. The exact two-sided p-value is 0.04590.
- **Replication trap.** Ignoring grouping, the unequal-variance test gives a standard error of 0.144 instead of 0.304. In [4,000 null experiments](results/null_trials.csv), the false positive rate was 55.0% for that approach and 5.3% for the paired test. The true oven effect is set to zero only for this check. The script also duplicates every reading and verifies that the paired contrasts stay unchanged.
- **Independent software.** [Minitab 22 output](minitab-check.txt) from the twelve differences agrees with the [Python result](results/estimates.csv) to within 0.0000001 for the p-value and both endpoints. This is a one-sample test on paired differences, separate from the exact randomization test. The native report is in Spanish.

## Reproduce

Run `python -m pip install -r requirements.txt` and `python run.py` in this folder. Seeds 36177 and 36178 separate the example from the null experiments. For the optional native check, run `pwsh -NoProfile -File ./minitab.ps1` on Windows with licensed Minitab 22. The [script](minitab.ps1) checks the round trip and the [ONET procedure](https://support.minitab.com/en-us/minitab/media/pdfs/notranslate/session_commands.pdf) against Python. It requires a new, empty worksheet.
