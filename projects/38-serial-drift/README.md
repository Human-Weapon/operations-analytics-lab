# Can a stable production line trip an alarm in two shifts out of three?

**Statistical process control · AR(1) innovations · Paired detection experiments**

Calibrate the alarm on shifts that preserve serial dependence. On a simulated label line with correlation 0.72 between adjacent readings, an independence-based upper CUSUM signaled during **68.12%** of stable shifts. The same chart recalibrated on correlated data signaled during **5.08%**. Try a residual chart in shadow mode and monitor its false alarm rate when the product changes.

![Stable-shift alarm rates and detection within twelve samples of a step](results/decision.png)

## Set the budget before measuring detection

A shift has 96 equally spaced readings and a stationary normal AR(1) baseline with unit marginal variance. Each method uses 12,000 independent calibration shifts to choose its own threshold. The 11,400th ordered maximum sets the cutoff. Alarms require strict exceedance. The false alarm budget applies to a whole shift. [NIST discusses the related average run length criterion](https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc3131.htm).

- **IID / Raw.** Set S at zero. Each reading updates S to the larger of zero and the previous S plus the reading minus 0.5. The IID calibration assumes independence. Raw uses correlation 0.72.
- **Residual.** Remove 0.72 times the preceding observation, including one warm-up reading. Divide by the innovation standard deviation. A persistent unit step becomes a sustained residual step of sqrt((1−0.72)/(1+0.72)) after the first reading. Use half that value as reference.
- **Peak.** Signal on a high individual reading. It faces the same shift budget as Raw and Residual.

## Decision and limitations

For a one-standard-deviation upward step after reading 48, the residual chart detected **10.78%** of all shifts in the next 12 readings. Raw detected 8.22% and Peak 10.00%. The paired gain over Raw was 2.57 percentage points, with a 95% Monte Carlo interval of 2.08 to 3.05. The interval versus Peak includes zero. A false alert before the change consumes the opportunity. Misses are assigned 49 readings in the capped delay measure, conditional on reaching the change without an alarm.

A correlation change to 0.90 raises the residual chart's stable-shift alarm rate to **20.77%**. None of these limits guarantees reliable operation on a new line. Re-estimate dependence, then run an independent confirmation period. The simulation assumes known baseline parameters, one-sided steps and Gaussian noise. For rows with zero change, every signal is false and the timely fields count false signals in readings 49–60.

[Thresholds](results/thresholds.csv) · [6,000 fresh shifts per scenario](results/performance.csv) · [Paired comparisons](results/paired.csv) · [Worked trace](results/trace.csv)

## Reproduce

Run `python -m pip install -r requirements.txt` and `python run.py`. The [script](run.py) reconstructs innovations, checks its vectorized chart against the scalar recurrence, and verifies that future step magnitude cannot affect earlier alarms. The paired intervals describe simulation error conditional on the frozen thresholds.
