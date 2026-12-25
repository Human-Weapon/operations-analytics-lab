# When does one more packer pay for the shift?

**Synthetic warehouse study · SimPy · DMAIC · 576 shift runs**

Keep the current team for ordinary days. For a predicted 25% demand surge, trial a third packer. This policy cuts the **mean daily late share from 34.56% to 0.03%** during a surge. Its expected cost advantage is **$688.82 per surge day** versus current staffing under the assumed penalties.

[One-page A3 report for the shift manager](results/a3.pdf) · [Preview the A3](results/a3.png)

![Average cost change and uncertainty by warehouse policy](results/decision.png)

## Define and measure

The fictional warehouse promises dispatch within 90 minutes of release. Each order joins a first-in, first-out picking line with four workers, then a packing line with two. Demand averages 320 or 400 orders. Releases cluster around minute 240 of an eight-hour shift. Line count affects both service times. [Example order stream](results/example_day.csv)

| Daily average | Current | Add a picker | Add a packer | Pre-sort |
|---|---:|---:|---:|---:|
| Normal cost | $48.36 | $231.44 | $184.00 | $92.40 |
| Surge cost | $873.57 | $1,053.92 | $184.75 | $252.15 |
| Surge share over 90 minutes | 34.56% | 34.41% | 0.03% | 5.69% |
| Mean of daily surge p90s | 130.1 min | 129.7 min | 58.9 min | 79.5 min |

## Analyze and improve

A fifth picker cuts average surge pick waiting from 21.77 to 7.69 minutes, yet downstream wait rises from 34.14 to 47.92 minutes. A third packer brings packing wait down to 0.86 minutes. This isolates the constrained stage in this model. The pre-sort alternative assumes a 17% reduction in packing time.

The costing includes $6 per late order, $34.50 per overtime worker-hour, $184 per added shift and $32 plus $0.19 per order for pre-sort. Common scheduled payroll is omitted. The whole crew in a stage stays until the last job at that stage finishes.

Each policy uses the same 72 daily order streams within its demand scenario. Resampling whole paired days 4,000 times gives a 95% percentile interval of **$645.62 to $734.00** for surge savings from the extra packer. Pre-sort costs less on 51 of the 72 surge days. The extra packer wins on average because expensive tail days dominate. An inaccurate surge forecast can reverse the decision. [Daily observations](results/days.csv) · [Policy summary](results/policies.csv)

## Control plan

In a simulated pilot, record predicted volume before the shift and compare forecast errors, packing waits, late share and added labor cost weekly. Review heavy-tail days separately. Revisit the trigger if it repeatedly classifies ordinary days as surges. Each simulated day starts empty and completes every release, with no cross-day backlog.

## Reproduce

Run `python -m pip install -r requirements.txt`, `python run.py` and `python a3.py` in this directory. The scripts check hand-calculated single-order times, conservation of orders, chronological event times and the reported shift averages. Charts can be rebuilt with the [shared figure script](../../tools/figures.py).
