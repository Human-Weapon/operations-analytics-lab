# When should a missing machine acknowledgment trigger an alert?

**Two event streams · Interval joins · 27 controlled replays**

During a one-hour interruption, **drain the backlog in order before admitting newer acknowledgments** if the source supports it. With four minutes of lateness and independent progress for each feed, ordered recovery preserved all 2,328 matching pairs. Allowing new arrivals to bypass that queue created **308 false alerts**. Waiting for the queue also had a cost. The 95th percentile delay on genuine missing acknowledgments reached 55 minutes after their deadlines.

![Buffered events during a one-hour pause and incorrect absence decisions under two restart orders](results/decision.png)

## What counts as missing?

A machine gets 12 minutes to confirm each command. A valid acknowledgment shares its job ID and has an event time between the command time and its deadline, inclusive. Multiple responses may be valid. The supervisor gets one alert only if no response qualified when the job closed.

The [generated inputs](results/inputs.csv) contain 2,209 commands and 189 genuinely missing acknowledgments per replay. Side 0 denotes commands and side 1 denotes responses. Seed 34001 fixes event times, retries and base delays of zero to three minutes. In the interruption tests, responses that would have arrived in minutes 160–219 queue up. From minute 220, four original arrival minutes drain per processing minute. Either all responses respect that queue or new arrivals pass the backlog.

| Four-minute policy | Ordered recovery, false alerts | Peak buffered rows | p95 wait for true alerts | New arrivals bypass backlog, false alerts |
|---|---:|---:|---:|---:|
| Minimum progress | 0 | 506 | 55 min | 308 |
| Maximum progress | 428 | 137 | 5 min | 332 |
| Directional progress | 0 | 483 | 55 min | 308 |

Peak rows and waits refer to ordered recovery. With bypass allowed, increasing the directional delay to 64 minutes prevented all false alerts here, while raising peak state to 1,030 rows and the p95 wait to 117 minutes. The appropriate delay depends on the source's recovery guarantee and the cost of a false escalation.

[All scenarios](results/summary.csv) · [Every absence alert](results/alerts.csv) · [Watermarks and state by minute](results/timeline.csv)

## Progress, eviction and validation

Each stream's watermark is its latest observed event minute minus the lateness allowance. The minimum and maximum rules use the slower and faster of these values for both inputs. The directional rule uses each source's own watermark for admission. Command state expires when response progress reaches its deadline. Response state expires when command progress reaches the response event time.

The simulator admits events strictly above the preceding watermark, matches both arrival orders and advances watermarks after the entire minute. A final marker at minute 390 closes all remaining jobs. Peak state counts input records after cleanup, excluding output logs and the source backlog. End markers influence the longest waits. A continuous feed without progress guarantees could retain records for much longer.

An exhaustive SQLite left join establishes every valid pair and true absence independently of arrival order. The checks cover deadline equality, retries, missing outputs, false matches and final cleanup. Replaying only data through minute 226 in reverse input order must reproduce all earlier alerts and state counts. All 27 trials reuse the same event trace, so they test mechanisms without estimating field incident rates.

[Apache Spark documents the trade-off between minimum and maximum watermarks and the timing of unmatched outputs](https://spark.apache.org/docs/latest/streaming/apis-on-dataframes-and-datasets.html). This local experiment defines its own minute boundaries, eviction rules and directional alternative. A deployment needs separate checks of engine behavior, queue capacity and checkpoint recovery.

## Reproduce

Run from this directory with Python 3.13 and assertions enabled.

```sh
python -m pip install -r requirements.txt
python -B run.py
```

[The script](run.py) generates all inputs locally, checks the results and rebuilds the tables and figure.
