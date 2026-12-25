# Should a print shop change its routing rule?

**Offline policy evaluation · Three fictional providers · One observed cost per job**

Advance the proposed rule to a controlled pilot under the base logging design. The estimated saving of **$2.13 per job** would leave **$14,389** over the next 9,000 jobs after a $4,800 setup charge. With sparse exploration the lower end of the modeled net interval drops to **−$1,280**. Collect more evidence before committing under that design.

![Four offline estimates compared with the known savings and sampling errors under two logging designs](results/decision.png)

## What the logs reveal

Orders vary by lot size, finishing requirement and distance. The incumbent sends distant jobs to provider 1 and other jobs to provider 0, except when exploring uniformly across all three. The proposed rule sends finishing jobs to provider 2, other bulk jobs to provider 1 and everything else to provider 0. Both rules are fixed in advance. [Eight job profiles](results/profiles.csv)

| Historical log | Random routing fraction | Effective sample size | Estimated USD saved per job | Approximate 95% interval | Simulator truth |
|---|---:|---:|---:|---:|---:|
| [Base](results/base_log.csv) | 36% | 1,597 | $2.13 | $1.72 to $2.55 | $2.16 |
| [Sparse](results/sparse_log.csv) | 3% | 144 | $1.94 | $0.39 to $3.48 | $1.62 |

The comparison is against continuing each randomized historical rule. Changing exploration changes the baseline cost as well as precision. Each log contains 9,000 independent jobs. The simulator uses profile-specific printing and freight charges and an independent fluctuation of up to 80 cents. For each late job, the print shop issues its customer a $30 credit, increasing the shop's cost by $30. Seed 29071 drives both experiments.

## Why matching alone overstates the case

The base log's observed mean cost minus the mean among jobs that happened to follow the proposal gives **$4.51** per job. That subset overrepresents profiles where both rules already agree. A simple additive cost model gives **−$0.36** because it omits interactions between provider and job type. Inverse probability weighting gives **$2.24**.

The [doubly robust estimator](https://arxiv.org/abs/1103.4601) combines the approaches. For each job let C denote observed cost, m the predicted cost of the proposed action and p its recorded assignment probability. Set w to 1/p on matching jobs and zero otherwise. Estimate the new cost as **m + w × (C − m)**. Subtract it from C to get a paired savings score. Five-fold cross-fitting trains the model on other jobs only. Aggregating identical feature rows makes each fit small.

The effective sample size is (Σw)² / Σw². The largest weight rises from 8.33 to 100 under sparse exploration. Approximate intervals use the sample standard deviation of paired scores divided by √9,000 and a 1.96 multiplier. [Evaluation and net estimates](results/evaluation.csv)

## Stress tests and limits

Across [200 fresh logs per setting](results/replications.csv), doubly robust errors had [RMSE](results/errors.csv) of $0.22 in the base design and $0.74 with sparse exploration. Intervals covered the exact expected saving 93% and 93.5% of the time. These are approximate intervals for expected savings. Realized future costs also vary.

For verification, the simulator integrates over all jobs and actions with known late probabilities. The script also checks the weighted correction for each profile using a deliberately wrong $40 prediction and rejects a zero-exploration design that never chooses some proposed actions. The analysis requires accurate logged probabilities, support for each proposed decision and stable outcomes. A volume shift could change provider congestion, pricing or service quality. Monitor those effects during the pilot.

## Reproduce

Run from this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```
