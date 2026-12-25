# How many batch slots keep overflow below ten shifts per million?

**Rare-event simulation · Stopped likelihood ratios · Exact finite-horizon queue model**

Reserve **15 slots** if arrivals are independent. If high-volume intervals cluster as in the stress scenario, budget for **23 slots**. At the assumed annual rent of $120 per slot, the difference is **$960 a year**. Check the persistence of high-volume intervals before committing to the smaller buffer.

![Minimum capacity for each arrival pattern and the spread of 100 importance estimates against an exact calculation](results/decision.png)

## How much does clustering matter?

| Arrival model | Minimum slots | Affected shifts per million | With one fewer slot | Annual rent |
|---|---:|---:|---:|---:|
| Independent | 15 | 4.378 | 11.566 | $1,800 |
| Bursty | 23 | 8.164 | 15.202 | $2,760 |

The fictional line starts each shift empty. Each of 60 intervals brings two jobs with probability 0.29 and zero otherwise. One job can be processed immediately each interval. Backlog becomes max(0, previous backlog + arrivals − 1). Overflow occurs the first time the remaining backlog **exceeds** the slot count. The measure counts affected shifts once regardless of how many jobs spill over. [Capacity decision](results/capacity.csv) · [Full frontier](results/frontier.csv)

The burst model starts in stationarity. Given the previous high-arrival indicator H, the next high probability is (1 − ρ) × 0.29 + ρ × H. Setting ρ to 0.25 keeps average inflow fixed. At 15 slots the burst model reaches **1,017.41 affected shifts per million**. The exact calculation propagates probability across backlog and previous-arrival states, removes [first-hit mass](results/first_hit.csv) and checks conservation every interval.

## Why ordinary simulation struggles

In the independent 15-slot case, ordinary simulation reported zero overflows in **95 of 100 runs**. Each run used 5,000 paths. The same number of paths under importance sampling gave a mean estimate of 4.388 per million and root mean squared error of 0.073 per million. Equal path counts give the two methods different compute costs. The exact recursion is preferable here and provides a benchmark for the simulator. [Comparison](results/comparison.csv) · [All runs](results/replications.csv)

The experiment uses seed 30061 and the change-of-measure principle in [Importance Sampling for Stochastic Simulation](https://web.stanford.edu/~glynn/papers/1989/GI89a.html). The specific mixture works as follows.

1. Pick a switch tick uniformly from 1 to 60. From that tick onward, draw high arrivals with probability 0.71. Earlier draws use 0.29. [Example paths](results/example_paths.csv) encode a high interval as 1 and use hit tick 0 for no overflow.
2. At each tick t, let r equal 0.71/0.29 for a high tick and 0.29/0.71 otherwise. Starting with S = 0, update S to (1 + S) × r. This sums the likelihood ratios for every switch already reached. The remaining 60 − t possible switches leave the observed prefix unchanged.
3. On first overflow at tick t, contribute 60 / (60 − t + S). Paths without overflow contribute zero. The average contribution estimates the original probability. Raw overflow counts under the modified draws cannot be used directly.

The audit enumerates all 256 eight-step paths and averages their full probabilities over all eight switch times. For each possible buffer it checks the weighted mass separately for every first-hit time against the exact recursion. Other checks cover impossible overflow, an all-high sequence under dependence and a bound on each importance weight.

## Limits and reproduction

The target and costs are hypothetical. Fixed service, empty starts and binary batch sizes simplify the process. The two dependence scenarios do not bound the behavior of an unmeasured line. The simulation comparison applies only to independent arrivals.

Use Python 3.13 in this directory with assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```
