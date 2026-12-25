# Can accelerated wear tests support a 700-hour durability promise?

**Censored Weibull regression · Model uncertainty · Independent low-stress challenge**

Defer the promise. Two models fit nearly equally well on a high-stress bench but place the probability of label roller failure by 700 hours on opposite sides of a hypothetical **3% limit**. Both upper bootstrap endpoints exceed 3%. Run a longer test near normal use before pricing a warranty.

![Bench failure curves and uncertainty in the projected risk at normal use](results/decision.png)

## Extrapolation risk

The virtual test uses three stress levels, 90 rollers each, with administrative censoring at 900 hours. Of 270 units, 119 failed and 151 were still running. An independent group of 1,100 at level 0.25 was followed to 700 hours. The intended use level is zero.

| Relationship with log scale | Negative log likelihood | Projected use risk | Bootstrap interval | Predicted at 0.25 |
|---|---:|---:|---:|---:|
| Linear in stress | 945.51 | 5.09% | 2.69–9.20% | 6.26% |
| Linear in log(1 + stress) | 945.23 | 1.86% | 0.71–4.72% | 3.27% |

The [challenge](results/challenge.csv) yielded 33 failures, or 3.00% with an exact 95% interval of 2.07–4.19%. It favors the second point prediction, but level 0.25 is still outside the desired operating condition. The data generator uses the logarithmic relationship by design. This recovery exercise says nothing about which law governs physical rollers.

## Estimation and falsification

- For shape k and scale η, survival at t equals exp(−(t/η)^k). Set log η = a + slope × g(stress). The generator uses shape 2.3 and scale 4,200 × (1 + stress)^(−1.18). Censored units contribute survival through their observed time, while failures contribute density.
- Let v denote log time, b equal minus k times slope, and d count observed failures. At the optimum, the sum of cumulative hazards equals d. Eliminate a analytically using k × a = logsumexp(k × v + b × g) − log d. Use damped Newton updates on k and b. Check the gradient, positive curvature and the original unprofiled likelihood for every fit.
- Draw 250 stratified bootstrap resamples, keeping the allocation of 90 rollers per level and pairing the two models within each draw. Intervals use the 2.5th and 97.5th percentiles. They describe uncertainty within one model, have Monte Carlo variation, and exclude uncertainty about model choice.
- As a negative control, dropping censored observations pushes both risk estimates above 74%. This selection retains short lifetimes disproportionately. The primary fits use every tested roller.

[Raw observations](results/tests.csv) · [Counts](results/counts.csv) · [Fit diagnostics](results/fits.csv) · [Bootstrap draws](results/bootstrap.csv) · [Projected curves](results/projection.csv)

Run `python -m pip install -r requirements.txt` and `python run.py`. The [implementation](run.py) separates bench and challenge generation with seeds 40023 and 40024. Stress is dimensionless. The exercise assumes independent lifetimes, a common failure mechanism and fixed censoring times. See NIST on [fitting acceleration models](https://itl.nist.gov/div898/handbook/apr/section4/apr42.htm) and [use-condition projections](https://www.itl.nist.gov/div898/handbook/apr/section4/apr43.htm).
