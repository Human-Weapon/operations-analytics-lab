# Sensor stream | Recovery after a six-hour outage

**Synthetic systems study · Python and SQLite · Virtual event clock**

Four of 16 devices lose their connection for six hours. The upstream gateway later sends buffered readings out of order, alongside duplicate messages and conflicting IDs. Should the dashboard treat a closed hourly total as final?

**Keep the first close provisional and display a completeness indicator.** During the replay, 623 readings arrived after their event hour had closed. The processor incorporated them, reconciled every one of the 768 pump-hour groups and kept 44 conflicting payloads in quarantine. A fast median refresh hid a long delay for the disconnected devices.

![Corrections by event hour and cumulative time to visibility](results/stream_quality.png)

## Pipeline

1. The synthetic generator creates 48 hours of data at three-minute intervals. The network layer shuffles arrival order, buffers four devices during hours 18–23 and injects both duplicates and changed copies. The order of receipt determines the source offset.
2. Every 30 simulated seconds, the consumer places a batch in a single SQLite transaction. The [schema](schema.sql) couples the event ledger, aggregate changes, exceptions and source checkpoint. Adjacent offsets are mandatory. After a restart, committed offsets are safe to replay.
3. Every event has a stable ID. The first payload wins. An exact duplicate increments the exception log. A conflicting copy goes to [quarantine](results/quarantine.csv). First arrival is correct by construction here. A real disagreement would require a separate source-of-truth review.
4. An event hour closes when the largest accepted event timestamp minus ten minutes reaches the end of the hour. Later readings can still update that hour. Any final windows still open when the source ends are included in reconciliation. The processor stores integer thousandths for exact sums.
5. The independent batch oracle groups the original event list before network corruption. It checks each event payload and every count and sum for all three signals. Neither the streaming aggregates nor the delivered log supply its expected values.

## Failure drills and evidence

| Check | Observed result |
|---|---|
| Input accounting | 15,943 deliveries = 15,360 accepted + 539 exact redeliveries + 44 conflicts |
| Mid-batch exception and reopen | Transaction rolled back to the prior checkpoint and aggregates |
| Commit followed by lost acknowledgement | Reopening and replaying the same batch preserved state |
| Replay of all offsets and an injected gap | No duplicate counts. The gap raised an error and preserved the ledger |
| Time to visibility | Median 64 seconds, p95 94 seconds, p99 14,956.3 seconds |

See the [audit counts](results/audit.csv), [edge-device sample](results/edge_device_sample.csv) and [hourly feed](results/hourly_readings.csv). The hourly feed names pump ID, event time in UTC, vibration in mm/s, temperature in °C and pressure in kPa. These fields are compatible with the predictive maintenance case. The 48-hour network exercise and the predictive study have separate generators and use different observation windows.

## Reproduce

From this directory, use Python 3.11 or later with assertions enabled.

```bash
python -m pip install -r requirements.txt
python run.py
```

The runner opens a temporary file-backed database with write-ahead logging and normal synchronization, injects restart scenarios, rebuilds the reports and releases the database. The checks exercise application rollback and repeated delivery under a single writer. Power failure, distributed execution and broker failover are outside the experiment. The delay figures follow a virtual clock with four seconds of processing time per refresh. They measure the scenario, independently of the machine running it.
