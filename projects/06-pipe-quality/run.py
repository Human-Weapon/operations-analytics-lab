"""Generate and audit a fictional diameter measurement study. All dimensions are mm."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy import stats
from scipy.special import gammaln


ROOT = Path(__file__).resolve().parent
DATA, OUT = ROOT / "data", ROOT / "results"
SEED = 651806
LSL, USL = 49.800, 50.200
ZERO_ERROR = 0.024
BIAS_LIMIT = 0.008
OPERATORS = np.array([-0.0015, -0.0005, 0.0005, 0.0015])
REPEAT_SD, CONTACT_SD = 0.0024, 0.0027
REFERENCE = np.array([49.850, 50.000, 50.150])
STABLE_GROUPS, GROUP_SIZE = 32, 5
SHIFT_GROUP = STABLE_GROUPS + 4


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(columns.split())
        writer.writerows(rows)


def crossed_trial(rng):
    """Three independent rounds per operator, with randomized part sequence."""
    parts = rng.normal(50.04, 0.045, size=15)
    contact = rng.normal(0, CONTACT_SD, (len(parts), len(OPERATORS)))
    y = np.empty((len(parts), len(OPERATORS), 3))
    rows = []
    for j, offset in enumerate(OPERATORS):
        for k in range(y.shape[2]):
            for i in rng.permutation(len(parts)):
                value = parts[i] + ZERO_ERROR + offset + contact[i, j] + rng.normal(0, REPEAT_SD)
                y[i, j, k] = round(value, 5)
                rows.append((len(rows) + 1, i + 1, j + 1, k + 1, f"{y[i, j, k]:.5f}"))
    write_csv(DATA / "crossed.csv", "sequence part operator trial diameter_mm", rows)
    return y


def crossed_anova(y):
    """Balanced two-way random effects. Pool interaction only when p >= 0.05."""
    a, b, repeats = y.shape
    cells = y.mean(axis=2)
    parts, operators, average = cells.mean(axis=1), cells.mean(axis=0), y.mean()
    interaction = cells - parts[:, None] - operators[None, :] + average
    sums = np.array([
        b * repeats * np.sum((parts - average) ** 2),
        a * repeats * np.sum((operators - average) ** 2),
        repeats * np.sum(interaction ** 2),
        np.sum((y - cells[:, :, None]) ** 2),
    ])
    df = np.array([a - 1, b - 1, (a - 1) * (b - 1), a * b * (repeats - 1)])
    np.testing.assert_allclose(sums.sum(), np.sum((y - average) ** 2), rtol=1e-11)
    ms_part, ms_operator, ms_interaction, error = sums / df
    p = stats.f.sf(ms_interaction / error, df[2], df[3])
    if p >= 0.05:
        error = ms_interaction = sums[2:].sum() / df[2:].sum()
    interaction_var = max(0.0, (ms_interaction - error) / repeats)
    op_var = max(0.0, (ms_operator - ms_interaction) / (a * repeats))
    part_var = max(0.0, (ms_part - ms_interaction) / (b * repeats))
    rr = error + op_var + interaction_var
    return {
        "interaction_p": float(p),
        "repeatability_variance": float(error),
        "operator_variance": float(op_var),
        "interaction_variance": float(interaction_var),
        "part_variance": float(part_var),
        "gage_variance": float(rr),
        "pct_study": float(100 * np.sqrt(rr / (rr + part_var))),
        "pct_tolerance": float(600 * np.sqrt(rr) / (USL - LSL)),
        "distinct_categories": max(1, int(1.41 * np.sqrt(part_var / rr))),
    }


def reference_checks(rng):
    """Estimate one common offset. Validate it on new readings at three standards."""
    shape = (len(REFERENCE), len(OPERATORS), 25)
    reference = REFERENCE[:, None, None]
    # Dedicated ring standards have a fixed seating geometry in this simulation.
    mean = reference + OPERATORS[None, :, None] + ZERO_ERROR
    training = (mean + rng.normal(0, REPEAT_SD, shape)).round(5)
    correction = round(float((training - reference).mean()), 8)
    validation = (mean + rng.normal(0, REPEAT_SD, shape)).round(5)
    t_star = stats.t.ppf(1 - 0.05 / (2 * shape[0] * shape[1]), shape[-1] - 1)
    readings, intervals = [], []
    for phase, values, adjustment in (("calibration", training, 0.0),
                                       ("holdout", validation, correction)):
        for i, nominal in enumerate(REFERENCE):
            for j in range(len(OPERATORS)):
                raw = values[i, j]
                bias = raw - nominal - adjustment
                half = t_star * bias.std(ddof=1) / np.sqrt(len(bias))
                low, high = bias.mean() - half, bias.mean() + half
                passed = bool(low >= -BIAS_LIMIT and high <= BIAS_LIMIT)
                intervals.append((phase, nominal, j + 1, bias.mean(), low, high, passed))
                for k, value in enumerate(raw):
                    readings.append((phase, nominal, j + 1, k + 1, f"{value:.5f}", adjustment))
    write_csv(DATA / "standards.csv", "phase reference_mm operator trial raw_mm subtract_mm", readings)
    write_csv(OUT / "bias.csv", "phase reference_mm operator bias_mm lower_mm upper_mm within_band",
              ((p, ref, op, f"{m:.8f}", f"{lo:.8f}", f"{hi:.8f}", ok)
               for p, ref, op, m, lo, hi, ok in intervals))
    return correction, intervals


def production(rng, correction):
    """Separate hourly subgroups of five different parts. The final block is a challenge."""
    shape = (STABLE_GROUPS + 12, GROUP_SIZE)
    true_od = rng.normal(50.04, 0.045, shape)
    true_od[SHIFT_GROUP - 1:] += 0.120
    operator = np.arange(shape[0]) % len(OPERATORS)
    raw = (true_od + OPERATORS[operator, None] + ZERO_ERROR
           + rng.normal(0, CONTACT_SD, shape) + rng.normal(0, REPEAT_SD, shape)).round(5)
    adjusted = (raw - correction).round(8)
    write_csv(DATA / "production.csv", "subgroup part_in_group operator phase raw_mm adjusted_mm",
              ((i + 1, j + 1, operator[i] + 1, "baseline" if i < STABLE_GROUPS else "monitor",
                f"{raw[i, j]:.5f}", f"{adjusted[i, j]:.8f}") for i, j in np.ndindex(shape)))
    return adjusted


def control_chart(y):
    """Freeze X-bar and S limits after the baseline window. One 3-sigma rule."""
    means, stdev = y.mean(axis=1), y.std(axis=1, ddof=1)
    n = y.shape[1]
    c4 = np.sqrt(2 / (n - 1)) * np.exp(gammaln(n / 2) - gammaln((n - 1) / 2))
    center = means[:STABLE_GROUPS].mean()
    sbar = stdev[:STABLE_GROUPS].mean()
    sigma = sbar / c4
    mean_half = 3 * sigma / np.sqrt(n)
    s_half = 3 * sigma * np.sqrt(1 - c4 ** 2)
    limits = [[center - mean_half, center, center + mean_half],
              [max(0, sbar - s_half), sbar, sbar + s_half]]
    alarms = (np.abs(means - center) > mean_half) | (np.abs(stdev - sbar) > s_half)
    write_csv(OUT / "chart.csv", "subgroup mean_mm stdev_mm signal",
              ((i + 1, f"{m:.8f}", f"{s:.8f}", bool(alarm))
               for i, (m, s, alarm) in enumerate(zip(means, stdev, alarms))))
    return np.array(limits), alarms


def challenge_chart(rng, limits, correction):
    """One-step alarm rates conditional on frozen baseline limits and offset."""
    sample = 20000
    offsets = rng.choice(OPERATORS, size=(sample, 1))
    values = (rng.normal(50.04, 0.045, (sample, GROUP_SIZE)) + offsets + ZERO_ERROR
              + rng.normal(0, CONTACT_SD, (sample, GROUP_SIZE))
              + rng.normal(0, REPEAT_SD, (sample, GROUP_SIZE))).round(5) - correction
    means, sds = values.mean(axis=1), values.std(axis=1, ddof=1)
    rows = []
    for change in (0.0, 0.03, 0.06, 0.12):
        flags = ((means + change < limits[0, 0]) | (means + change > limits[0, 2])
                 | (sds < limits[1, 0]) | (sds > limits[1, 2]))
        count = int(flags.sum())
        interval = stats.binomtest(count, sample).proportion_ci(method="wilson")
        rows.append((change, sample, count, count / sample, interval.low, interval.high))
    write_csv(OUT / "sensitivity.csv",
              "upward_shift_mm subgroups signals rate lower_95 upper_95", rows)


def capability(y):
    """Within uses the root of pooled sample variance. Overall uses sample SD."""
    within = np.sqrt(y.var(axis=-1, ddof=1).mean(axis=-1))
    overall = y.std(axis=(-2, -1), ddof=1)
    mean = y.mean(axis=(-2, -1))
    distance = np.minimum(USL - mean, mean - LSL)
    return {"cp": (USL - LSL) / (6 * within), "cpk": distance / (3 * within),
            "pp": (USL - LSL) / (6 * overall), "ppk": distance / (3 * overall)}


def evaluate(y, alarms, gage, holdout_passed, rng):
    baseline = y[:STABLE_GROUPS]
    normal_p = stats.shapiro(baseline.ravel()).pvalue
    checks = {
        "precision": (gage["pct_tolerance"] <= 10 and gage["pct_study"] <= 10
                      and gage["distinct_categories"] >= 5),
        "reference_bias": holdout_passed,
        "stability": not alarms[:STABLE_GROUPS].any(),
        "normal_screen": normal_p >= 0.05,
    }
    report = {"gates": {k: bool(v) for k, v in checks.items()}, "shapiro_p": float(normal_p),
              "monitor_alarms": (np.flatnonzero(alarms[STABLE_GROUPS:]) + STABLE_GROUPS + 1).tolist(),
              "baseline": None, "monitor": None}
    if all(checks.values()):
        estimates = capability(baseline)
        draws = rng.integers(STABLE_GROUPS, size=(4000, STABLE_GROUPS))
        resampled = capability(baseline[draws])
        report["baseline"] = {
            key: {"estimate": float(value),
                  "interval_95": np.quantile(resampled[key], [0.025, 0.975]).tolist()}
            for key, value in estimates.items()
        }
    return report


def verify_minitab(report):
    with (OUT / "minitab.csv").open(encoding="utf-8-sig") as stream:
        native = {row["metric"]: float(row["value"]) for row in csv.DictReader(stream)}
    expected = {key: report["gage"][key] for key in
                ("gage_variance", "pct_study", "distinct_categories")}
    expected["gage_six_sigma_mm"] = report["gage"]["pct_tolerance"] * (USL - LSL) / 100
    expected.update({name: result["estimate"] for name, result in report["baseline"].items()})
    if set(native) != set(expected):
        raise ValueError("Native results have unexpected or missing metrics")
    for name, value in expected.items():
        np.testing.assert_allclose(native[name], value, rtol=1e-7, atol=1e-12, err_msg=name)
    print(f"Verified {len(expected)} native Minitab metrics.")


def plot_study(y, limits, alarms, intervals, report):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, muted, teal, rust = "#12293C", "#446274", "#00796C", "#B33F22"
    plt.rcParams.update({"font.size": 10, "text.color": ink, "axes.labelcolor": muted,
                         "xtick.color": muted, "ytick.color": muted, "axes.linewidth": 0})
    fig = plt.figure(figsize=(14, 7.6), facecolor="#F4F7F9")
    fig.text(.055, .93, "PIPE DIAMETER    /    SIMULATED MEASUREMENT STUDY",
             fontsize=11, color=teal, weight="bold")
    fig.text(.055, .86, "The gage was precise, yet it read high", fontsize=26, weight="bold")
    fig.text(.055, .805, f"Gage R&R used {report['gage']['pct_tolerance']:.2f}% of tolerance. "
             f"Reference checks found a +{report['correction_mm'] * 1000:.2f} µm offset. "
             "The chart below tracks production after correction.", fontsize=12)
    left = fig.add_axes([.083, .183, .345, .46])
    fig.text(.055, .714, "Reference bias by operator", fontsize=15, weight="bold")
    fig.text(.055, .673, "Each line is a simultaneous interval for one reference and operator.",
             fontsize=9, color=muted)
    left.axvspan(-BIAS_LIMIT * 1000, BIAS_LIMIT * 1000, color="#D7F2EB")
    left.axvline(0, color=teal, lw=.8, ls="--", ymax=.87)
    for level in (4.5, 8.5):
        left.axhline(level, color="#CCDCE2", lw=.9)
    for idx, (phase, _, _, avg, low, high, _) in enumerate(intervals):
        color = teal if phase == "holdout" else rust
        row = 12 - idx % 12
        left.plot([low * 1000, high * 1000], [row, row], color=color, lw=2)
        left.scatter(avg * 1000, row, color=color, s=26, zorder=3)
    left.set(ylim=(.5, 13.8), xlim=(-10, 31), xlabel="Mean error (µm)",
             xticks=[-8, 0, 8, 16, 24], yticks=[10.5, 6.5, 2.5],
             yticklabels=["49.85 mm", "50.00 mm", "50.15 mm"])
    left.tick_params(length=0, pad=7)
    left.text(0, 12.95, "Holdout", ha="center", color=teal, weight="bold")
    left.text(24, 12.95, "Initial", ha="center", color=rust, weight="bold")
    fig.text(.055, .06, "Bias band ±8 µm    /    12 of 12 holdout intervals inside",
             fontsize=10, weight="bold", color=teal)

    fig.text(.49, .714, "Production shifted at subgroup 36", fontsize=15, weight="bold")
    fig.text(.49, .673, "Five pieces per hour. The dotted lines are three-sigma control limits.",
             fontsize=9, color=muted)
    x = np.arange(1, len(y) + 1)
    for i, (series, bounds, label) in enumerate(zip(
            [y.mean(axis=1), y.std(axis=1, ddof=1)], limits, ["Mean (mm)", "SD (mm)"])):
        ax = fig.add_axes([.55, .438 - .255 * i, .405, .205])
        ax.axvspan(STABLE_GROUPS + .5, len(y) + .5, color="#FDEAE2")
        ax.axhline(bounds[1], c=teal, lw=1)
        for bound in bounds[::2]:
            ax.axhline(bound, c=muted, ls=(0, (3, 3)), lw=1)
        ax.plot(x, series, "-o", color=ink, lw=1.2, markersize=3)
        flagged = alarms & ((series < bounds[0]) | (series > bounds[2]))
        ax.scatter(x[flagged], series[flagged], c=rust, s=28, zorder=3)
        ax.set(xlim=(.5, len(y) + .5), ylabel=label, xticks=[1, 8, 16, 24, 32, 36, 44])
        ax.tick_params(length=0, pad=5)
        ax.ticklabel_format(style="plain", useOffset=False, axis="y")
        if i == 1:
            ax.set_xlabel("Hourly subgroup   /   monitoring starts at 33")
    cpk = report["baseline"]["cpk"]["estimate"]
    fig.text(.49, .06, f"Baseline Cpk {cpk:.2f}    /    Shifted window excluded from capability",
             fontsize=10, weight="bold", color=rust)
    fig.savefig(OUT / "study.png", dpi=150, metadata={"Software": "Matplotlib"})
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Compare to archived Minitab results")
    args = parser.parse_args()
    DATA.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    streams = np.random.SeedSequence(SEED).spawn(5)
    study_rng, ref_rng, line_rng, boot_rng, challenge_rng = map(np.random.default_rng, streams)
    readings = crossed_trial(study_rng)
    gage = crossed_anova(readings)
    correction, intervals = reference_checks(ref_rng)
    passed = all(row[-1] for row in intervals if row[0] == "holdout")
    y = production(line_rng, correction)
    limits, alarms = control_chart(y)
    challenge_chart(challenge_rng, limits, correction)
    report = evaluate(y, alarms, gage, passed, boot_rng)
    report.update(seed=SEED, gage=gage, correction_mm=correction,
                  mean_limits_mm=limits[0].tolist(), s_limits_mm=limits[1].tolist())
    summary = json.dumps(report, indent=2, allow_nan=False) + "\n"
    (OUT / "summary.json").write_text(summary, encoding="utf-8", newline="\n")
    print(summary)
    np.testing.assert_allclose(crossed_anova(readings - correction)["gage_variance"],
                               gage["gage_variance"], rtol=1e-10)
    if (any(row[-1] for row in intervals if row[0] == "calibration")
            or not passed or abs(correction - ZERO_ERROR) > 0.001):
        raise ValueError("The reference checks did not identify and correct the planted bias")
    if report["baseline"] is None or not report["monitor_alarms"]:
        raise ValueError("Review measurement and process gates before interpreting the result")
    if report["monitor_alarms"][0] != SHIFT_GROUP:
        raise ValueError("The first alarm did not coincide with the simulated disturbance")
    plot_study(y, limits, alarms, intervals, report)
    if args.verify:
        verify_minitab(report)


if __name__ == "__main__":
    main()
