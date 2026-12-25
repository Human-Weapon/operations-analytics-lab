"""Generate a pump fleet, train at fixed cutoffs, and audit actionable warnings."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


OUT = Path(__file__).resolve().parent / "results"
EPOCH = datetime(2024, 1, 1, tzinfo=timezone.utc)
DAYS = 140
HOURS = DAYS * 24
MIN_LEAD = 48
MAX_LEAD = 96
FEATURES = ("vibration_mean_12h", "vibration_change_12h_vs_96h_ago",
            "vibration_sd_24h", "temperature_change_12h_vs_96h_ago",
            "pressure_change_12h_vs_96h_ago", "pressure_sd_24h")
RATES = {"miss": 12000, "visit": 450, "unnecessary": 1200}


def timestamp(hour):
    return (EPOCH + timedelta(hours=int(hour))).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_csv(name, header, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


@dataclass
class Panel:
    name: str
    start: int
    pumps: np.ndarray
    times: np.ndarray
    features: np.ndarray
    labels: np.ndarray
    failures: dict


def make_telemetry(rng, shift):
    """Simulate sensors with mixed wear, load spikes and abrupt failures."""
    hour = np.arange(HOURS)
    load = np.repeat(rng.normal(0, 0.5, DAYS), 24) + np.sin(2 * np.pi * hour / 24)
    wear = np.zeros(HOURS)
    shocks = np.zeros(HOURS)
    events = []
    onset = int(rng.integers(12, 38)) * 24
    while onset < HOURS - 72:
        events.append(onset)
        duration = int(rng.integers(105, 210)) if rng.random() > 0.18 else 28
        severity = rng.uniform(0.8, 1.8)
        wear[onset - duration:onset] = severity * (np.arange(duration) / duration) ** 1.3
        # A repair resets wear. Event times are jittered relative to the daily score.
        onset += int(rng.integers(650, 1220))
    for _ in range(8):
        start = int(rng.integers(0, HOURS - 72))
        shocks[start:start + int(rng.integers(5, 60))] += rng.uniform(0.5, 1.6)
    vibration = (rng.uniform(1.6, 2.7) + shift + 0.12 * load + 1.08 * wear
                 + 0.77 * shocks + rng.normal(0, 0.23, HOURS))
    temp = (rng.uniform(47, 54) + 0.75 * load + 5 * wear
            + 1.8 * shocks + rng.normal(0, 1.3, HOURS))
    pressure = (rng.uniform(890, 1020) + 9 * load - 25 * wear + 4 * shocks
                + rng.normal(0, 12 + 4 * wear, HOURS))
    return np.column_stack((vibration, temp, pressure)).round(3), np.array(events)


def trailing_features(sensors, t):
    # The daily job runs before the observation at t, so every window is right-open.
    recent = sensors[t - 12:t]
    previous = sensors[t - 108:t - 96]
    change = recent.mean(axis=0) - previous.mean(axis=0)
    day = sensors[t - 24:t]
    return [recent[:, 0].mean(), change[0], day[:, 0].std(), change[1],
            change[2], day[:, 2].std()]


def build_panel(name, start, ids, shift):
    rows, pumps, scores, labels, failures = [], [], [], [], {}
    for pump in ids:
        rng = np.random.default_rng(73000 + pump)
        sensors, events = make_telemetry(rng, shift)
        failures[pump] = events + start
        for t in range(120, HOURS - MAX_LEAD + 1, 24):
            rows.append(trailing_features(sensors, t))
            scores.append(t + start)
            pumps.append(pump)
            labels.append(np.any((events >= t + MIN_LEAD) & (events < t + MAX_LEAD)))
        if pump == ids[0] and name == "test":
            first = events[0]
            write_csv("sensor_window.csv", ["pump_id", "event_time_utc", "vibration_mm_s",
                      "temperature_c", "pressure_kpa"],
                      ([f"P{pump:03d}", timestamp(i + start), *sensors[i]]
                       for i in range(first - 144, first + 6)))
            cut = first - MIN_LEAD
            assert np.array_equal(trailing_features(sensors, cut),
                                  trailing_features(sensors[:cut], cut))
    return Panel(name, start, np.array(pumps), np.array(scores), np.array(rows),
                 np.array(labels, dtype=float), failures)


def sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -35, 35)))


def design(features, mean, std):
    return np.column_stack((np.ones(len(features)), (features - mean) / std))


def fit(train):
    """Newton updates for L2 logistic regression. Intercept stays unpenalized."""
    mean = train.features.mean(axis=0)
    std = train.features.std(axis=0)
    x = design(train.features, mean, std)
    beta = np.zeros(x.shape[1])
    penalty = np.diag([0.0] + [2.0] * len(FEATURES))
    for _ in range(50):
        p = sigmoid(x @ beta)
        gradient = x.T @ (p - train.labels) + penalty @ beta
        hessian = x.T @ (x * (p * (1 - p))[:, None]) + penalty
        step = np.linalg.solve(hessian, gradient)
        beta -= step
        if np.max(np.abs(step)) < 1e-8:
            return mean, std, beta
    raise RuntimeError("Logistic regression did not converge")


def credit(events, t):
    future = events[(events >= t + MIN_LEAD) & (events < t + MAX_LEAD)]
    return int(future[0]) if len(future) else None


def assess(panel, signal, threshold):
    """Match alerts to failures once. Cooldown applies to all alerts."""
    counts, alerts, matches = {}, [], {}
    for pump, events in panel.failures.items():
        alert_times = panel.times[(panel.pumps == pump) & (signal >= threshold)]
        next_allowed = -1
        visits, caught = 0, 0
        for t in alert_times:
            if t < next_allowed:
                continue
            visits += 1
            next_allowed = t + 48
            event = credit(events, t)
            matched = event is not None and (pump, event) not in matches
            if matched:
                matches[pump, event] = t
                caught += 1
            alerts.append((f"P{pump:03d}", timestamp(t), timestamp(event) if matched else "",
                           int(event - t) if matched else ""))
        misses, false = len(events) - caught, visits - caught
        counts[pump] = (len(events), caught, false, misses, visits)
    return np.array(list(counts.values())), alerts, matches


def cost(counts, rates=RATES):
    return (counts[..., 3] * rates["miss"] + counts[..., 4] * rates["visit"]
            + counts[..., 2] * rates["unnecessary"])


def tune(validation, signal):
    # Include the option to dispatch nobody. Break ties in favor of fewer visits.
    cutoffs = np.unique(np.r_[np.quantile(signal, np.linspace(0.72, 1, 100)),
                              signal.max() + 1])
    candidates = []
    for cutoff in cutoffs:
        per_pump, _, _ = assess(validation, signal, cutoff)
        candidates.append((cost(per_pump).sum(), per_pump[:, 4].sum(), cutoff))
    return min(candidates)[2]


def draw(totals, uncertainty, delta):
    navy, teal, muted = "#112b46", "#007a70", "#53667b"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.3))
    fig.subplots_adjust(left=0.06, right=0.96, bottom=0.31, top=0.69, wspace=0.42)
    fig.text(0.055, 0.91, "Reliability  /  Synthetic pump fleet", color=teal, weight="bold")
    fig.text(0.055, 0.805, "Which warnings justify a field visit?", fontsize=22,
             weight="bold", color=navy)
    labels = ["Vibration", "Multisensor"]
    values = [totals[:, 1] / totals[:, 0] * 100, totals[:, 2], cost(totals) / 1000]
    units = ["{:.1f}%", "{:.0f}", "${:,.1f}k"]
    for ax, title, col, format_string in zip(axes, ["Failures warned", "Unmatched visits",
                                                   "Modeled cost"], values, units):
        ax.bar(range(2), col, width=0.59, color=[muted, teal])
        limit = max(1, max(col))
        ax.set_ylim(0, limit * 1.32)
        for i, value in enumerate(col):
            ax.text(i, value + limit * 0.04, format_string.format(value), ha="center",
                    color=navy, weight="bold", fontsize=13)
        ax.set_title(title, loc="center", pad=9, color=navy, fontsize=12)
        ax.set_xticks([0, 1], labels, color=navy)
        ax.tick_params(axis="x", length=0, pad=9)
        ax.set_yticks([])
        ax.spines[:].set_visible(False)
        ax.axhline(0, color="#bdd0da")
    low, high = uncertainty / 1000
    fig.text(0.055, 0.135, f"Threshold cost less multisensor cost   ${delta / 1000:,.1f}k"
             f"      |      Paired 95% bootstrap interval   ${low:,.1f}k to ${high:,.1f}k",
             weight="bold", color=navy)
    fig.text(0.055, 0.069, f"Test only  /  {totals[0, 0]} failures  /  Actionable lead time"
             " from 48 to under 96 hours  /  Illustrative USD", color=muted, fontsize=10)
    fig.savefig(OUT / "warning_comparison.png", dpi=155, facecolor="white")
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    assert [credit(np.array([gap]), 0) for gap in (47, 48, 95, 96)] == [None, 48, 95, None]
    train = build_panel("train", 0, range(1, 49), 0)
    val = build_panel("validation", HOURS, range(49, 69), 0.08)
    test = build_panel("test", 2 * HOURS, range(69, 101), 0.15)
    panels = [train, val, test]
    assert len(set().union(*(p.failures.keys() for p in panels))) == 100
    assert all(a.times.max() + MAX_LEAD <= b.start for a, b in zip(panels, panels[1:]))
    write_csv("splits.csv", ["split", "first_score", "last_score", "pumps", "scores",
                              "positive_scores", "failures"],
              ((p.name, timestamp(p.times.min()), timestamp(p.times.max()), len(p.failures),
                len(p.times), int(p.labels.sum()), sum(map(len, p.failures.values()))) for p in panels))
    mean, std, beta = fit(train)
    write_csv("model.csv", ["feature", "train_mean", "train_sd", "coefficient"],
              [("intercept", "", "", beta[0]), *zip(FEATURES, mean, std, beta[1:])])
    val_prob = sigmoid(design(val.features, mean, std) @ beta)
    test_prob = sigmoid(design(test.features, mean, std) @ beta)
    methods = [("vibration", val.features[:, 0], test.features[:, 0]),
               ("multisensor", val_prob, test_prob)]
    metrics, groups, ledger = [], [], []
    for name, val_signal, test_signal in methods:
        cutoff = tune(val, val_signal)
        per_pump, alerts, matches = assess(test, test_signal, cutoff)
        groups.append(per_pump)
        total = per_pump.sum(axis=0)
        failures, hits, false, missed, visits = total
        assert hits + missed == failures and hits + false == len(alerts) == visits
        assert all(MIN_LEAD <= event - t < MAX_LEAD for (_, event), t in matches.items())
        assert sum(int(test.labels[test.pumps == p].sum()) for p in test.failures) == failures * 2
        metrics.append((name, round(float(cutoff), 8), *total, round(hits / failures, 4),
                        round(hits / visits, 4) if visits else "", cost(total)))
        ledger += [(name, *row) for row in alerts]
        write_csv(f"{name}_failures.csv", ["pump_id", "failure_time_utc", "warning_received"],
                  ((f"P{p:03d}", timestamp(event), int((p, event) in matches))
                   for p, events in test.failures.items() for event in events))
    write_csv("test_metrics.csv", ["policy", "threshold", "failures", "warned", "unmatched_visits",
                                   "missed", "visits", "recall", "precision", "cost_usd"], metrics)
    write_csv("alert_audit.csv", ["policy", "pump_id", "alert_time_utc", "matched_failure_utc",
                                  "lead_hours"], ledger)
    differences = cost(groups[0]) - cost(groups[1])
    rng = np.random.default_rng(921)
    bootstrap = rng.choice(differences, (4000, len(differences))).sum(axis=1)
    low, high = np.quantile(bootstrap, [0.025, 0.975])
    write_csv("paired_bootstrap.csv", ["draws", "pump_count", "cost_gap_usd", "p025", "p975"],
              [(len(bootstrap), len(differences), differences.sum(), round(low), round(high))])
    totals = np.array(groups).sum(axis=1)
    write_csv("cost_sensitivity.csv", ["miss_penalty_usd", "vibration_usd", "multisensor_usd"],
              ((penalty, *cost(totals, dict(RATES, miss=penalty))) for penalty in [3000, 6000, 12000, 24000]))
    draw(totals, np.array([low, high]), differences.sum())
    print((OUT / "test_metrics.csv").read_text(encoding="utf-8"))
    print("Passed lead-time, split, feature and alert reconciliation checks.")


if __name__ == "__main__":
    main()
