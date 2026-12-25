# Which join keys deserve extra workers?

**Many-to-many joins · Budgeted replication · 72 paired trials**

When frequent keys move between batches, sample **256 of 8,192** incoming rows to decide where to place work and how much to split each key. With two shards per key, balancing their placement reduced peak output from 4.569 to **2.556 times the average**. Varying the split with the same sample brought the ratio down to **1.483**.

![Worker imbalance with six routing rules under persistent and rotating key skew](results/decision.png)

## A workload that can change

Sixteen simulated workers join 8,192 synthetic parts to a catalog with 48 keys and two to ten matching rows per key. In the skewed scenarios, three keys have sampling weights 28, 14 and 8. All other weights are one. The three busy keys deliberately coincide on one ordinary worker. They either persist or rotate to a new worker. Uniform demand is the counterexample.

| Routing rule | Uniform | Persistent | Rotating |
|---|---:|---:|---:|
| Ordinary assignment | 1.465 | 8.707 | 8.534 |
| Two shards per key, cyclic placement | 1.321 | 4.670 | 4.569 |
| Two shards per key, balanced placement | 1.237 | 2.559 | 2.556 |
| Previous batch, balanced placement | 1.148 | **1.108** | 5.002 |
| Current sample, cyclic placement | 1.453 | 1.582 | 1.499 |
| Current sample, balanced placement | 1.395 | 1.402 | **1.483** |

Entries average each trial's peak output divided by its average worker output. Prior counts win under persistent skew. Under uniform demand, choosing shard counts from the small sample performed worse than keeping two shards per key with the same balanced placement. Inspect the distribution before replacing an existing plan.

[Results and intervals](results/comparison.csv) · [Every worker](results/workers.csv) · [First trial of each scenario](results/sample.csv)

## Choosing a split

The catalog has a hard budget of two copies per row **on average**. A key may use up to 16 workers. For a proposed maximum shard load `L`, the fewest shards for key `k` are `max(1, ceil(count[k] × catalog_rows[k] / L))`. Each shard needs a full copy of that key's catalog rows. Binary search finds the smallest feasible integer limit on estimated average shard output, checking that the next smaller limit fails. Counts come from the previous batch or a simple random sample without replacement.

Rows route by their ID modulo the assigned number of shards. Cyclic placement maps key and shard to `(5 × key + 7 × shard) mod 16`. Balanced placement processes the largest predicted shards first, choosing the least loaded worker without that key. The exact shard limit applies to the estimate. Placement is greedy, and realized key counts can differ.

## Evidence and limitations

The rotating trials separate two changes. Switching the fixed split from cyclic to balanced placement reduced the mean peak by **6,398.17 pairs**. Holding balanced placement and the current sample fixed, choosing the number of shards by key saved another **3,636.42 pairs** on the busiest worker. This second change won 20 of 24 trials with a paired 95% bootstrap interval of 2,500.46–4,707.71 fewer pairs. Mean catalog copies fell from 2 to 1.791.

In [the comparison table](results/comparison.csv), the first interval and win count use `uniform_split` as the cyclic reference. The last four columns use `uniform_balanced` as the reference. Seeds 32001 and 32002 control the trials and 4,000 whole-trial resamples. These intervals condition on one deliberately difficult collision pattern.

The verifier enumerates all matching ID pairs independently and checks every routing result, worker placement and replication limit. Pair counts approximate work when row widths and comparison costs are similar. This local simulation excludes network timing, sampling overhead, memory spills and CPU heterogeneity.

[SharesSkew](https://arxiv.org/abs/1512.03921) studies frequent-key allocation and communication costs. [Spark adaptive join handling](https://spark.apache.org/docs/latest/sql-performance-tuning.html) splits skewed partitions, while [Fabric monitoring guidance](https://learn.microsoft.com/en-us/fabric/data-engineering/spark-monitoring-best-practices) discusses tuning and observing the workload. Validate a proposed change on actual task metrics before deployment.

## Reproduce

Run from this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```

[The script](run.py) generates all inputs locally, checks the results and rebuilds the tables and figure.
