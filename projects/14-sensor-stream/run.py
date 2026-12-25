"""A replayable event-time processor with injected crashes and an independent oracle."""

from collections import defaultdict
import csv
from dataclasses import dataclass, astuple
from datetime import datetime, timedelta, timezone
from itertools import groupby
from pathlib import Path
import random
import sqlite3
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
START = datetime(2024, 10, 12, tzinfo=timezone.utc)
PUMPS = 16
WINDOWS = 48
EVERY = 180
LATENESS = 600
BATCH_CLOCK = 30


def timestamp(second):
    return (START + timedelta(seconds=second)).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_csv(name, columns, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


@dataclass(frozen=True)
class Reading:
    event_id: str
    pump: str
    second: int
    vibration: int
    temperature: int
    pressure: int


def source():
    """Build pristine telemetry and a separate delivery log with network faults."""
    rng = random.Random(8719)
    clean, network = [], []
    for second in range(0, WINDOWS * 3600, EVERY):
        for number in range(69, 69 + PUMPS):
            pump = f"P{number:03d}"
            event = Reading(f"{pump}-{second:06d}", pump, second,
                            rng.randint(1450, 3750), rng.randint(43000, 61100),
                            rng.randint(850000, 1090000))
            clean.append(event)
            receipt = second + rng.randint(1, 75)
            if rng.random() < 0.018:
                receipt += rng.randint(1200, 8400)
            # Four edge devices buffer data for six hours and drain in random order.
            if number < 73 and 18 * 3600 <= second < 24 * 3600:
                receipt = 24 * 3600 + rng.randint(1, 360)
            network.append((receipt, event))
            if rng.random() < 0.035:
                network.append((receipt + rng.randint(1, 3000), event))
            if rng.random() < 0.003:
                changed = Reading(event.event_id, pump, second, event.vibration + 100,
                                  event.temperature, event.pressure)
                network.append((receipt + 6200, changed))
    network.sort(key=lambda record: record[0])
    return clean, [(offset, arrived, event)
                   for offset, (arrived, event) in enumerate(network)]


def visible_time(record):
    # Virtual time only. All records in a micro-batch share the same refresh timestamp.
    receipt = record[1]
    return ((receipt + BATCH_CLOCK - 1) // BATCH_CLOCK) * BATCH_CLOCK + 4


def connect(path):
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
    return conn


class SimulatedCrash(Exception):
    """Abort a batch after a valid reading has been inserted."""


def checkpoint(conn):
    return conn.execute("SELECT last_offset, max_event_second FROM checkpoint").fetchone()


def apply_reading(conn, offset, event, high, visible):
    previous = conn.execute(
        "SELECT event_id, pump_id, event_second, vibration_milli, temperature_milli,"
        " pressure_milli FROM events WHERE event_id=?", (event.event_id,)).fetchone()
    if previous:
        reason = "redelivery" if previous == astuple(event) else "id_conflict"
        conn.execute("INSERT INTO exceptions VALUES(?,?,?,?)",
                     (offset, event.event_id, reason, event.vibration))
        return high

    hour = event.second // 3600
    delayed = int((hour + 1) * 3600 <= high - LATENESS)
    conn.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",
                 (*astuple(event), visible, delayed))
    conn.execute("""
        INSERT INTO hourly VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(pump_id, hour_index) DO UPDATE SET
            n = n + 1,
            n_corrected = n_corrected + excluded.n_corrected,
            vibration_sum = vibration_sum + excluded.vibration_sum,
            temperature_sum = temperature_sum + excluded.temperature_sum,
            pressure_sum = pressure_sum + excluded.pressure_sum
        """, (event.pump, hour, 1, delayed, event.vibration, event.temperature, event.pressure))
    return max(high, event.second)


def commit(conn, batch, interrupt=False):
    with conn:
        last, high = checkpoint(conn)
        for offset, arrived, event in batch:
            if offset <= last:
                continue
            if offset != last + 1:
                raise ValueError("Non-contiguous delivery log")
            high = apply_reading(conn, offset, event, high, visible_time((offset, arrived, event)))
            if interrupt:
                raise SimulatedCrash
            last = offset
        conn.execute("UPDATE checkpoint SET last_offset=?, max_event_second=?", (last, high))


def audit_state(conn):
    return (checkpoint(conn), conn.execute("SELECT count(*) FROM events").fetchone(),
            conn.execute("SELECT count(*) FROM exceptions").fetchone(),
            conn.execute("SELECT * FROM hourly ORDER BY pump_id, hour_index").fetchall())


def recover_and_replay(path, log):
    conn = connect(path)
    batches = [list(group) for _, group in groupby(log, key=visible_time)]
    restart_at, ack_at = len(batches) // 3, 2 * len(batches) // 3
    for i, batch in enumerate(batches):
        if i == restart_at:
            before = audit_state(conn)
            try:
                commit(conn, batch, interrupt=True)
            except SimulatedCrash:
                conn.close()
                conn = connect(path)
                assert audit_state(conn) == before
            else:
                raise AssertionError("Expected rollback was not exercised")
        commit(conn, batch)
        if i == ack_at:
            # The commit succeeded while the upstream acknowledgement was lost.
            saved = audit_state(conn)
            conn.close()
            conn = connect(path)
            commit(conn, batch)
            assert audit_state(conn) == saved
    saved = audit_state(conn)
    commit(conn, log)
    assert audit_state(conn) == saved
    assert checkpoint(conn)[0] == len(log) - 1
    try:
        commit(conn, [(len(log) + 1, *log[-1][1:])])
    except ValueError:
        assert audit_state(conn) == saved
    else:
        raise AssertionError("Offset gap accepted")
    return conn


def reconcile(conn, clean):
    # Independent batch oracle uses the pristine generator output, before transmission.
    groups = defaultdict(list)
    for event in clean:
        groups[event.pump, event.second // 3600].append(event)
    expected = {key: (len(rows), sum(x.vibration for x in rows),
                      sum(x.temperature for x in rows), sum(x.pressure for x in rows))
                for key, rows in groups.items()}
    actual = conn.execute("""
        SELECT pump_id, hour_index, n, vibration_sum, temperature_sum, pressure_sum
        FROM hourly ORDER BY pump_id, hour_index
    """).fetchall()
    assert expected == {(row[0], row[1]): row[2:] for row in actual}
    immutable = conn.execute("""
        SELECT event_id, pump_id, event_second, vibration_milli, temperature_milli,
               pressure_milli FROM events ORDER BY event_id
    """).fetchall()
    assert sorted(astuple(ev) for ev in clean) == immutable
    return len(expected)


def export(conn, log, n_groups):
    hourly = conn.execute("""
        SELECT pump_id, hour_index, n, n_corrected, vibration_sum, temperature_sum, pressure_sum
        FROM hourly ORDER BY hour_index, pump_id
    """).fetchall()
    write_csv("hourly_readings.csv", ["pump_id", "event_time_utc", "n", "n_corrected",
                                     "vibration_mm_s", "temperature_c", "pressure_kpa"],
              ((pump, timestamp(h * 3600), n, late, *(f"{s / (1000*n):.5f}" for s in sums))
               for pump, h, n, late, *sums in hourly))
    exceptions = dict(conn.execute("SELECT reason, count(*) FROM exceptions GROUP BY reason"))
    delays = np.array([row[0] for row in conn.execute(
        "SELECT visible_second - event_second FROM events")])
    p50, p95, p99 = np.quantile(delays, [0.5, 0.95, 0.99])
    corrected = sum(row[3] for row in hourly)
    assert len(log) == len(delays) + sum(exceptions.values())
    assert exceptions["id_conflict"] > 0 and exceptions["redelivery"] > 0
    assert corrected == conn.execute("SELECT sum(corrected_closed_hour) FROM events").fetchone()[0]
    assert min(delays) >= 0 and corrected > 0
    write_csv("audit.csv", ["metric", "value"], [
        ("delivered", len(log)), ("unique", len(delays)), *sorted(exceptions.items()),
        ("late_closed_hour", corrected), ("reconciled_pump_hours", n_groups),
        ("visible_p50_s", round(p50, 1)), ("visible_p95_s", round(p95, 1)),
        ("visible_p99_s", round(p99, 1)), ("max_s", delays.max())])
    write_csv("quarantine.csv", ["source_offset", "event_id", "kept_vibration_mm_s",
                                 "rejected_vibration_mm_s"],
              conn.execute("""
                SELECT source_offset, event_id, vibration_milli/1000.0, rejected_vibration_milli/1000.0
                FROM exceptions JOIN events USING (event_id)
                WHERE reason = 'id_conflict' ORDER BY source_offset
              """))
    sample = [record for record in log if record[2].pump == "P069"
              and record[2].second // 3600 in (17, 18, 19, 24)]
    write_csv("edge_device_sample.csv", ["source_offset", "event_id", "pump_id",
                                    "event_time_utc", "arrival_utc", "vibration_mm_s",
                                    "temperature_c", "pressure_kpa"],
              ((offset, x.event_id, x.pump, timestamp(x.second), timestamp(received),
                x.vibration / 1000, x.temperature / 1000, x.pressure / 1000)
               for offset, received, x in sample))
    return hourly, delays


def draw(hourly, delays):
    navy, teal, gray, orange = "#112b46", "#007a70", "#53667b", "#C05A25"
    fig, (left, right) = plt.subplots(1, 2, figsize=(13.8, 5.8))
    fig.subplots_adjust(top=0.70, bottom=0.28, left=0.075, right=0.965, wspace=0.28)
    fig.text(0.053, 0.91, "Data engineering  /  Event-time simulation", color=teal,
             fontsize=12, weight="bold")
    fig.text(0.053, 0.81, "Can a delayed sensor change a closed hour?",
             fontsize=22, color=navy, weight="bold")
    corrections = np.zeros(WINDOWS)
    for _, h, _, corrected, *_ in hourly:
        corrections[h] += corrected
    arrivals = np.arange(WINDOWS)
    left.bar(arrivals, corrections, color=np.where((arrivals >= 18) & (arrivals < 24),
                                                   orange, teal), width=0.84)
    left.set_xlim(-1, WINDOWS)
    left.set_title("Post-close corrections by event hour", pad=11, loc="left", color=navy,
                   weight="bold", fontsize=12)
    left.set_ylabel("Readings")
    left.set_xlabel("Hour since start (UTC)")
    left.set_xticks([0, 6, 12, 18, 24, 30, 36, 42, 47])
    ordered = np.sort(delays)
    right.plot(ordered, 100 * np.arange(1, len(ordered) + 1) / len(ordered), color=teal, lw=2.4)
    right.set_xscale("log")
    right.set_xlim(15, 30000)
    right.set_ylim(0, 105)
    right.set_xticks([30, 120, 900, 3600, 21600], ["30s", "2m", "15m", "1h", "6h"])
    right.set_xlabel("Event to dashboard refresh (log scale)")
    right.set_ylabel("Readings visible (%)")
    right.set_title("Cumulative visibility under simulated lag", loc="left", pad=11,
                    weight="bold", color=navy, fontsize=12)
    p95, p99 = np.quantile(delays, [0.95, 0.99])
    right.text(0.48, 0.39, f"95th percentile   {p95 / 60:.1f} min\n"
               f"99th percentile   {p99 / 3600:.1f} hours", transform=right.transAxes,
               color=navy, weight="bold", linespacing=1.8, fontsize=11)
    for ax in (left, right):
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dae4eb", linewidth=0.8)
        ax.spines[:].set_visible(False)
        ax.tick_params(colors=gray, labelsize=9, length=0, pad=6)
        ax.xaxis.label.set_color(gray)
        ax.yaxis.label.set_color(gray)
    fig.text(0.054, 0.105, "Orange bars mark six hours of buffering on four devices."
             f"    |    {int(corrections.sum()):,} late readings restored    |    {len(hourly)} pump-hours reconciled",
             color=navy, weight="bold", fontsize=11)
    fig.text(0.054, 0.045, "Synthetic telemetry  /  UTC windows  /  10-minute watermark delay"
             "  /  Visibility follows a virtual clock", color=gray, fontsize=10)
    fig.savefig(OUT / "stream_quality.png", dpi=145, facecolor="white")
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    clean, log = source()
    with tempfile.TemporaryDirectory() as folder:
        conn = recover_and_replay(Path(folder) / "stream.db", log)
        try:
            n_groups = reconcile(conn, clean)
            hourly, delays = export(conn, log, n_groups)
        finally:
            conn.close()
    draw(hourly, delays)
    print((OUT / "audit.csv").read_text(encoding="utf-8"))
    print("Rollback, restart, replay, gap detection and clean-source reconciliation passed.")


if __name__ == "__main__":
    main()
