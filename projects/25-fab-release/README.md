# Is the factory faster, or are orders waiting outside?

**Production control · Reentrant routing · Matched discrete-event simulation**

Pilot a release limit of **150 nominal minutes of unfinished work at machine B**. Across 9,600 synthetic test lots it cut average customer lead time from 331.6 to **296.4 minutes** against immediate release. A simpler four-lot cap came within 2.1 minutes and $0.98 per lot. Use that alternative if tracking future visits costs more than the incremental saving.

![Customer time split between waiting outside and processing in the plant, with late-order percentages for four policies](results/decision.png)

## Count both clocks

| Rule | Before release | In the plant | Total minutes | Late | Cost per lot |
|---|---:|---:|---:|---:|---:|
| Release immediately | 0.0 | 331.6 | 331.6 | 27.89% | $59.04 |
| Two lots | 632.9 | 143.4 | 776.3 | 72.42% | $155.73 |
| Four lots | 96.2 | 202.2 | 298.5 | 22.20% | $40.68 |
| 150 minutes at B | 101.3 | 195.1 | 296.4 | 21.66% | $39.70 |

A two-lot cap minimized time inside the plant among the tested limits. It also left orders waiting 633 minutes on average before admission. The customer clock starts when the order arrives and continues through completion. [Results by operating condition](results/summary.csv)

## A bottleneck that lots revisit

Four single-server machines use first-in, first-out queues. Standard lots follow A–B–C–B–D and initially require 43 nominal minutes at B. Longer jobs visit A and B again before D, for 64 nominal minutes at B. The workload rule admits the head order only if all remaining B visits of released lots plus that order fit the limit. Each completed B operation removes its nominal minutes. Actual service times vary. The release decision sees neither future outages nor actual unfinished durations.

A campaign begins empty, receives 120 orders and runs until all finish. Machine B pauses for outages and resumes interrupted work. Each rule sees identical arrivals, outages and lot-specific service requirements. The promised windows are 360 and 480 minutes. Cost per order is `$0.08 × minutes inside + $0.01 × minutes outside + $0.20 × late minutes + $75 if late`.

The [development search](results/selection.csv) compared eight count caps and eight workload limits on 32 campaigns. Each family’s lowest-cost setting and the fastest internal count cap were frozen before 80 fresh test campaigns and 48 stress campaigns with shorter intervals between outages.

## Evidence and limits

Against immediate release, the workload rule cut average lead time by **35.22 minutes**, with a 95% interval of **29.00 to 42.28 minutes** from 4,000 paired campaign resamples. The four-lot comparison gave a cost advantage of $0.66–$1.32 per lot for the workload rule, with a slight output reduction from 22.15 to 22.14 lots per day. Under stress, 49.15% of workload-controlled lots still missed their promise. [Paired differences](results/paired.csv) · [Every campaign](results/paths.csv)

The simulator verifies that the area under the in-plant population curve equals summed time in the plant, with an equivalent identity for the external queue. It checks machine exclusivity, operation order, interruptions and each completion against a separate minute-level clock in the serial case. Inspect the first test campaign’s [orders](results/lots.csv), [outages](results/outages.csv), [operations](results/steps.csv) and [releases](results/timing.csv).

This stylized model omits batching, changeovers and ongoing backlog. Its results concern finite campaigns. The research motivation is a comparison of lot release rules in semiconductor fabrication. [Bahaji and Kuhl, RIT](https://repository.rit.edu/article/1009/)

## Reproduce

Run the [source](run.py) from this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```
