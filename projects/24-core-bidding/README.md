# What is a quality report worth before buying returned parts?

**Remanufacturing · Bayesian acquisition · Exact value of information**

Pay **$48 for lot B’s history report**. If it is green, buy B immediately. If it is amber, pay $40 for A’s report. Buy A on green and pass on both lots on amber. This rule raises expected net savings by **$31.71 per decision** compared with buying B without reports.

![Expected gains over no reports and the effect of raising the price of the report on lot B](results/decision.png)

## The option to stop

The B report alone adds just $0.46 after fees. Its real value here is deciding whether to buy more information. B is green 51.44% of the time. On that branch, A’s report would leave the purchase unchanged. On an amber B, buying A’s report lifts the remaining expected value from $103.28 to $167.64 after its fee. [Posterior decisions for every branch](results/posterior.csv)

| Reports purchased | Gross savings | Report fees | Net savings |
|---|---:|---:|---:|
| None | $349.59 | $0.00 | $349.59 |
| A only | $379.03 | $40.00 | $339.03 |
| B only | $398.05 | $48.00 | $350.05 |
| Both up front | $448.73 | $88.00 | $360.73 |
| B first, A if needed | $448.73 | $67.42 | $381.30 |

Totals use unrounded values. The adaptive policy also saves $20.58 in fees relative to buying both reports. With A fixed at $40, the [whole-dollar price test](results/fees.csv) first rejects both reports at $80 for B. [Policy comparison](results/summary.csv)

## Assumptions and decision model

All lots, prices and quality probabilities are synthetic. A contains 14 cores offered at $1,060 and B contains 16 at $1,180. Demand is 17 units with probability 72% and 23 otherwise. A usable part saves $145 against buying new up to demand. Excess usable units bring $30 and unusable cores bring $6. The buyer can take either lot, both or neither.

The [prior](results/states.csv) puts 36%, 14%, 15% and 35% on the joint quality states low/low, low/high, high/low and high/high for A/B. Given these states, each lot’s usable count is binomial and its history report is an independent noisy signal. The [inputs](results/inputs.csv) specify yield and signal probabilities. The script convolves yields when buying both lots and averages payoffs over demand.

After a report, multiply each state probability by the likelihood of the result and normalize. At each information state the buyer chooses the larger of the best expected purchase value now and `expected value after another report − its fee`. Fees already paid are sunk. Ties favor stopping.

## When to walk away

A [shift in prior quality](results/prior_shift.csv) puts 75% probability on both lots being high quality. Under that mix, following the original rule earns $749.72 against $841.98 for buying B directly. Calibrate both report accuracy and supplier quality before paying for a real signal.

A second calculation evaluates all **804 deterministic decision trees** directly from joint state and report probabilities and recovers the same optimum. Tests also cover uninformative and prohibitively expensive reports. Free reports are worth $99.13 over no reports. Perfect knowledge of the two quality states is worth $235.22 while realized yields and demand remain unknown. [Information bounds](results/information.csv)

The model assumes fixed offers, no processing bottleneck, known conditional distributions and no penalty for waiting. Uncertain input quality in remanufacturing motivates this constructed example. See Denizel, Ferguson and Souza, *Multiperiod Remanufacturing Planning With Uncertain Quality of Inputs*, DOI 10.1109/TEM.2009.2024506.

## Reproduce

Run the [source](run.py) from this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```
