# Does the 99th percentile really exceed 500 ms?

**Distributed aggregation · 1.8 million synthetic requests · Strict threshold**

For a fixed alert, ask each shard for its total requests and the number above 500 ms. These two counts per shard answered all 360 windows correctly using **64 bytes per window**. A weighted average of local p99 values used the same payload and got **105 decisions wrong**. Keep a histogram too when an analyst needs the shape of the distribution.

![Alert errors and packed payload by summary method, with zero decision errors for counters and guarded summaries](results/decision.png)

## One threshold, two different reporting needs

The pooled p99 is observation `r = ceil(0.99 × n)` in ascending order. It exceeds 500 ms exactly when more than `n − r` requests exceed 500 ms. Here each window contains 5,000 observations. At 50 slow requests the alert stays off. At 51 it turns on. Counts cannot reconstruct the actual percentile.

| Summary | Missed alerts | False alarms | Mean bytes | Mean absolute relative p99 error |
|---|---:|---:|---:|---:|
| Raw observations | 0 | 0 | 20,000 | 0% |
| Weighted local p99 | 93 | 12 | 64 | 12.88% |
| 10% logarithmic bins | 9 | 0 | 1,015 | 6.98% |
| 5% logarithmic bins | 0 | 12 | 1,831 | 3.04% |
| 1% logarithmic bins | 6 | 0 | 6,683 | 0.42% |
| 5% bins with a threshold check | 0 | 0 | 1,846 | 3.04% |
| Exact counts | 0 | 0 | 64 | Unavailable |

[Results by regime](results/summary.csv) · [All estimates and decisions](results/windows.csv) · [Local summaries](results/shards.csv)

The guarded method asks for exact counts only when the selected bin straddles 500 ms. It made **88 second requests** while retaining the original approximate p99. This requires accessible source records or counters. For a known threshold and tight response deadline, sending the counts up front avoids the extra round trip.

## What breaks a percentile rollup?

Seed 33001 generates eight unequal shards of 75 to 2,000 observations and three regimes of 120 windows each. Slow responses occur across shards, concentrate on one 250-request shard, or fall close to the threshold. The weighted average missed all 66 alerts in the concentrated regime. All errors of the three unguarded histograms occurred near the threshold. Bin alignment helps explain why shrinking the error tolerance did not always reduce alert mistakes.

For relative tolerance `a`, the histogram uses `g = (1 + a) / (1 − a)`. Bin `k` covers `(g^(k−1), g^k]` and reports `2 × g^k / (1 + g)`. Add per-bin frequencies before selecting the pooled rank. This implements positive logarithmic bins inspired by [Masson et al., DDSketch](https://www.vldb.org/pvldb/vol12/p2195-masson.pdf) without bin collapse. [Fabric Kusto supports merging t-digests](https://learn.microsoft.com/en-us/kusto/query/tdigest-merge-aggregation-function?view=microsoft-fabric), a different summary algorithm.

## Validation and scope

A full sort checks the independently selected order statistic. Every merge must equal a one-pass histogram under reversed and regrouped inputs. Every estimate must satisfy its relative tolerance. Rank distance measures the gap between 99% and the empirical interval from the fraction strictly below the estimate to the fraction at or below it.

Values are positive integer milliseconds up to 2,000. Modeled sizes use 32-bit fields, one per raw reading, two per shard for weighted p99 or counters, and one bin count plus two fields per occupied bin per shard for histograms. Headers, transport latency and memory overhead are excluded. The alert identity depends on the nearest-rank convention.

## Reproduce

Run from this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```

[The script](run.py) generates all inputs locally, checks the results and rebuilds the tables and figure.
