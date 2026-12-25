"""Forecast tomorrow's surge regime and replay the third-packer decision."""

import csv
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


OUT = Path(__file__).resolve().parent / "results"
START = date(2022, 12, 5)  # Monday. First four weeks supply the lag history.
SITES = ("A", "B", "C", "D", "E", "F")
N = len(SITES)
FIT = 4 * 7
CAL = FIT + 78 * 7
TEST = CAL + 26 * 7
END = TEST + 52 * 7
DATA_SEED = 16027
BOOT_SEED = 16028
DRAWS = 5000
# Independent assumptions in cents, rounded from case 01's simulated policy means.
PEAK_BENEFIT = 68_882
NORMAL_PENALTY = 13_564


def write_table(name, columns, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns.split())
        writer.writerows(rows)


def day(t):
    return START + timedelta(days=int(t))


def usd(cents):
    return f"{cents / 100:.2f}"


def logistic(z):
    return np.exp(-np.logaddexp(0, -z))


@dataclass
class History:
    # Rows are consecutive days. Each column describes exactly one warehouse.
    promotion: np.ndarray
    reservations: np.ndarray
    peak: np.ndarray


def simulate():
    """A peak is the simulated 400-order regime, observable only after the shift."""
    rng = np.random.default_rng(DATA_SEED)
    shape = (END, N)
    campaign = rng.random((END, 1)) < 0.085
    promo = (campaign | (rng.random(shape) < 0.065)).astype(int)
    week_effect = np.repeat(rng.normal(0, 0.5, END // 7), 7)
    common = week_effect + rng.normal(0, 0.5, END)
    # These orders are already reserved at yesterday's close, before the regime draw.
    reservations = rng.poisson(52 + 7 * common[:, None] + 9 * promo, size=shape)
    peak = np.zeros(shape, dtype=int)
    weekday = [0.65, 0.20, -0.20, 0, 0.45, -0.55, -0.85]
    site_effect = np.array([-0.55, -0.35, -0.15, 0.05, 0.2, 0.4])
    for t in range(END):
        score = (-2.65 + site_effect + weekday[t % 7] + 0.45 * np.cos(2 * np.pi * t / 364)
                 + 1.25 * promo[t] + 0.075 * (reservations[t] - 52) + 0.45 * common[t])
        if t:
            score += 0.85 * peak[t - 1]
        if t >= 7:
            score += 0.45 * peak[t - 7]
        # Change the base rate after training. The analyst never sees this term.
        peak[t] = rng.random(N) < logistic(score + 0.4 * (t >= CAL))
    return History(promo, reservations, peak)


def features(h):
    """Build [day, site, feature] predictors at the previous day's close."""
    t = np.arange(FIT, END)[:, None]
    s = np.arange(N)
    cumulative = np.vstack([np.zeros(N), h.peak.cumsum(axis=0)])
    columns = {
        "intercept": 1,
        "promotion": h.promotion[FIT:],
        "reservations_minus_52_per_10": (h.reservations[FIT:] - 52) / 10,
        "peak_lag_1": h.peak[FIT-1:END-1],
        "peak_lag_7": h.peak[FIT-7:END-7],
        "peak_rate_last_28": (cumulative[FIT:END] - cumulative[:END-FIT]) / FIT,
        "annual_cos": np.cos(2 * np.pi * t / 364),
        "annual_sin": np.sin(2 * np.pi * t / 364),
    }
    columns.update({f"site_{SITES[i]}": s == i for i in range(1, N)})
    columns.update({f"weekday_{i}": t % 7 == i for i in range(1, 7)})
    x = np.stack(np.broadcast_arrays(*columns.values()), axis=-1)
    return list(columns), x


def fit_logit(x, y, ridge):
    """Newton's method with no penalty on the intercept."""
    x = x.reshape(-1, x.shape[-1])
    y = y.ravel()
    b = np.zeros(x.shape[1])
    penalty = np.eye(len(b)) * ridge
    penalty[0, 0] = 0
    for _ in range(50):
        p = logistic(x @ b)
        gradient = x.T @ (p - y) + penalty @ b
        if np.max(np.abs(gradient)) < 1e-8:
            return b
        hessian = (x.T * (p * (1 - p))) @ x + penalty
        b -= np.linalg.solve(hessian, gradient)
    raise RuntimeError("Logistic fit did not converge")


def forecast(h):
    names, x = features(h)
    # Every warehouse advances through the same temporal cutoffs.
    train = h.peak[FIT:CAL]
    beta = fit_logit(x[:CAL-FIT], train, ridge=1.0)
    scores = x[CAL-FIT:] @ beta
    cal_scores = scores[:TEST-CAL]
    adjustment = fit_logit(np.stack([np.ones_like(cal_scores), cal_scores], axis=-1),
                           h.peak[CAL:TEST], ridge=0.0)
    holdout = scores[TEST-CAL:]
    rates = train.reshape(-1, 7, N).mean(axis=0)
    forecasts = {
        "weekday": rates[np.arange(TEST, END) % 7],
        "raw": logistic(holdout),
        "calibrated": logistic(adjustment[0] + adjustment[1] * holdout),
    }
    return dict(zip(names, beta, strict=True)), adjustment, forecasts


def threshold(benefit=PEAK_BENEFIT, penalty=NORMAL_PENALTY):
    if benefit <= 0 or penalty <= 0:
        raise ValueError("Both cost inputs must be positive")
    return penalty / (benefit + penalty)


def authorize(p, cutoff):
    # At equality, stay with the two scheduled packers.
    return p > cutoff


def savings(peak, extra, benefit=PEAK_BENEFIT, penalty=NORMAL_PENALTY):
    return np.where(extra, np.where(peak, benefit, -penalty), 0).astype(np.int64)


def policy_replay(y, predictions):
    p = predictions["calibrated"]
    rules = {
        "never": np.zeros_like(y, dtype=bool),
        "always": np.ones_like(y, dtype=bool),
        "weekday": authorize(predictions["weekday"], threshold()),
        "raw": authorize(predictions["raw"], threshold()),
        "half": authorize(p, 0.5),
        "economic": authorize(p, threshold()),
    }
    rows, totals = [], {}
    for policy, extra in rules.items():
        hit = int(y[extra].sum())
        false = int(extra.sum()) - hit
        miss = int(y.sum()) - hit
        correct_normal = y.size - hit - false - miss
        totals[policy] = savings(y, extra)
        loss = miss * PEAK_BENEFIT + false * NORMAL_PENALTY
        net = totals[policy].sum()
        assert net == hit * PEAK_BENEFIT - false * NORMAL_PENALTY
        assert loss + net == y.sum() * PEAK_BENEFIT
        assert correct_normal == ((y == 0) & ~extra).sum()
        rows.append((policy, extra.sum(), hit, false, miss, correct_normal,
                     usd(net), usd(loss)))
    write_table("policies.csv", "policy shifts_added peaks_covered normal_days_staffed "
                "peaks_missed normal_days_skipped savings_vs_never_usd loss_vs_perfect_usd", rows)
    return rules, totals


def paired_bootstrap(totals):
    # Resample complete Monday-Sunday weeks across all sites, paired across policies.
    rng = np.random.default_rng(BOOT_SEED)
    weeks = (END - TEST) // 7
    indices = rng.integers(weeks, size=(DRAWS, weeks))
    intervals = {}
    rows = []
    for base, values in totals.items():
        if base == "economic":
            continue
        gap = totals["economic"] - values
        weekly = gap.reshape(weeks, 7, N).sum(axis=(1, 2))
        assert weekly.sum() == gap.sum()
        draws = weekly[indices].sum(axis=1)
        lo, hi = np.quantile(draws, [0.025, 0.975])
        intervals[base] = (gap.sum(), lo, hi)
        rows.append((base, weeks, DRAWS, usd(gap.sum()), usd(lo), usd(hi)))
    write_table("paired_bootstrap.csv", "economic_vs weeks draws gain_usd low_95_usd high_95_usd", rows)
    return intervals


def sensitivity(y, p, fixed):
    rows = []
    for benefit in (PEAK_BENEFIT // 2, PEAK_BENEFIT, 3 * PEAK_BENEFIT // 2):
        for penalty in (NORMAL_PENALTY // 2, NORMAL_PENALTY, 3 * NORMAL_PENALTY // 2):
            cutoff = threshold(benefit, penalty)
            extra = authorize(p, cutoff)
            amounts = [usd(savings(y, action, benefit, penalty).sum())
                       for action in (extra, fixed, authorize(p, 0.5), True)]
            rows.append((usd(benefit), usd(penalty), cutoff, extra.sum(), *amounts))
            if benefit == PEAK_BENEFIT and penalty == NORMAL_PENALTY:
                assert np.array_equal(extra, fixed)
    write_table("sensitivity.csv", "peak_benefit_usd normal_penalty_usd cutoff shifts_added "
                "recalculated_usd fixed_cutoff_usd half_usd always_usd", rows)


def evaluate(y, forecasts):
    metrics, bins, curves = [], [], {}
    for name, p in forecasts.items():
        assert p.shape == y.shape and np.all((0 <= p) & (p <= 1))
        for group, idx in [("all", slice(None)), *zip(SITES, range(N))]:
            observed, prob = y[:, idx], p[:, idx]
            metrics.append((name, group, observed.size, observed.mean(), prob.mean(),
                            np.mean((prob - observed) ** 2)))
        if name == "weekday":
            continue  # Repeated site-weekday rates create many ties.
        curves[name] = []
        ordered = np.argsort(p.ravel(), kind="stable")
        for i, group in enumerate(np.array_split(ordered, 10), 1):
            prob = p.ravel()[group]
            actual = y.ravel()[group]
            bins.append((name, i, len(group), prob.min(), prob.max(), prob.mean(),
                         actual.mean(), actual.sum()))
            curves[name].append((prob.mean(), actual.mean()))
    write_table("accuracy.csv", "forecast site shifts peak_rate mean_forecast brier_score", metrics)
    write_table("reliability.csv", "forecast decile shifts min_p max_p mean_p peak_rate peaks", bins)
    return curves


def export_ledger(h, model, calibration, forecasts, rules, delta):
    periods = [("history", 0, FIT), ("train", FIT, CAL),
               ("calibration", CAL, TEST), ("test", TEST, END)]
    write_table("history.csv", "shift_date site period planned_promotion reserved_at_prior_close peak",
                ((day(t), site, label, h.promotion[t, i], h.reservations[t, i], h.peak[t, i])
                 for label, start, end in periods for t in range(start, end)
                 for i, site in enumerate(SITES)))
    write_table("model.csv", "stage term coefficient",
                [*(("train", k, v) for k, v in model.items()),
                 ("calibration", "intercept", calibration[0]),
                 ("calibration", "raw_log_odds", calibration[1])])
    write_table("decisions.csv", "decision_date shift_date site peak weekday_p raw_p calibrated_p "
                "authorize_50pct authorize_economic economic_savings_usd",
                ((day(t-1), day(t), site, h.peak[t, i], forecasts["weekday"][j, i],
                  forecasts["raw"][j, i], forecasts["calibrated"][j, i], int(rules["half"][j, i]),
                  int(rules["economic"][j, i]), usd(delta[j, i]))
                 for j, t in enumerate(range(TEST, END)) for i, site in enumerate(SITES)))


def audit(h, model, adjustment, forecasts):
    assert START.weekday() == 0 and all(t % 7 == 0 for t in (FIT, CAL, TEST, END))
    assert all(a.shape == (END, N) for a in (h.peak, h.promotion, h.reservations))
    assert np.isin(h.peak, [0, 1]).all() and np.isin(h.promotion, [0, 1]).all()
    assert (h.reservations >= 0).all() and len(set(SITES)) == N
    # Verify each rolling feature against an explicit right-open window.
    names, x = features(h)
    for t in range(FIT, END):
        row = x[t-FIT]
        assert np.array_equal(row[:, names.index("peak_lag_1")], h.peak[t-1])
        assert np.array_equal(row[:, names.index("peak_lag_7")], h.peak[t-7])
        assert np.array_equal(row[:, names.index("peak_rate_last_28")], h.peak[t-28:t].mean(axis=0))
    # Rewrite every realized label from the cutoff onward. At that origin, even the
    # mutated day's peak is still unknown. Overwrite later bookings and promotions too.
    for t in (CAL, TEST, TEST + 183, END - 1):
        alternative = replace(h, peak=h.peak.copy(), promotion=h.promotion.copy(),
                              reservations=h.reservations.copy())
        alternative.peak[t:] = 1 - alternative.peak[t:]
        alternative.promotion[t+1:] = 1 - alternative.promotion[t+1:]
        alternative.reservations[t+1:] += 10
        new_model, new_adjustment, revised = forecast(alternative)
        assert model == new_model
        assert np.array_equal(forecasts["weekday"], revised["weekday"])
        if t >= TEST:
            assert np.array_equal(adjustment, new_adjustment)
            through_origin = slice(None, t - TEST + 1)
            for key in forecasts:
                assert np.array_equal(forecasts[key][through_origin], revised[key][through_origin])
    cutoff = threshold()
    sample = np.array([0, np.nextafter(cutoff, 0), cutoff, np.nextafter(cutoff, 1), 1])
    assert authorize(sample, cutoff).tolist() == [False, False, False, True, True]
    assert threshold(1, 1) == 0.5
    assert savings([0, 1, 0, 1], [0, 0, 1, 1]).tolist() == [0, 0, -13_564, 68_882]


def draw(curves, intervals, covered, peaks):
    ink, teal, blue, muted, grid = "#152D42", "#04786C", "#366F9F", "#536679", "#DFE6E9"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.spines.bottom": False, "axes.spines.left": False,
                         "axes.labelcolor": muted, "xtick.color": muted, "ytick.color": ink,
                         "xtick.major.size": 0, "ytick.major.size": 0})
    fig = plt.figure(figsize=(13, 6.4), facecolor="white")
    fig.text(0.05, 0.925, "WAREHOUSE FORECASTS    /    NEXT-SHIFT STAFFING", color=teal, weight="bold")
    fig.text(0.05, 0.84, f"A {threshold():.2%} staffing cutoff covered {covered} of {peaks} peaks",
             size=19, weight="bold")
    fig.text(0.05, 0.78, "Six simulated warehouses   /   52 test weeks   /   "
             "One staffing decision per site per day", color=muted, size=12)

    left = fig.add_axes([0.086, 0.235, 0.295, 0.422])
    left.set_title("Observed peaks by forecast decile", loc="left", color=ink, weight="bold",
                   fontsize=12, pad=13)
    left.set_axisbelow(True)
    left.grid(color=grid)
    left.plot([0, 0.8], [0, 0.8], color=muted, ls="--", lw=1.2)
    for key, label, color, marker in [("raw", "Raw", blue, "s"), ("calibrated", "Calibrated", teal, "o")]:
        left.plot(*np.array(curves[key]).T, color=color, marker=marker, ms=5, label=label, lw=1.6)
    ticks = np.arange(0, 0.81, 0.2)
    left.set_xticks(ticks, [f"{x:.0%}" for x in ticks])
    left.set_yticks(ticks, [f"{x:.0%}" for x in ticks])
    left.set(xlim=(0, 0.8), ylim=(0, 0.8), xlabel="Average predicted probability",
             ylabel="Observed peak rate")
    left.legend(loc="upper left", frameon=False, fontsize=10)

    right = fig.add_axes([0.552, 0.235, 0.353, 0.422])
    right.set_title("Gain from the calibrated economic rule", loc="left", color=ink, weight="bold",
                    fontsize=12, pad=13)
    labels = {"never": "Never add", "always": "Always add", "weekday": "Site + weekday",
              "half": "50% cutoff", "raw": "Raw, same cutoff"}
    right.set_axisbelow(True)
    right.grid(axis="x", color=grid)
    right.axvline(0, color=muted, lw=1)
    for i, key in enumerate(labels):
        net, low, high = np.asarray(intervals[key]) / 100_000
        shade = teal if low > 0 else blue
        right.errorbar(net, i, xerr=[[net - low], [high - net]], fmt="o",
                       color=shade, lw=2.3, ms=7, capsize=5)
        right.text(high + 7, i, f"${net:.1f}k", va="center", weight="bold", fontsize=10)
    right.set_yticks(range(len(labels)), labels.values(), fontsize=10)
    right.set(xlim=(-10, 245), ylim=(4.5, -0.5), xlabel="Additional modeled savings in thousands of USD")
    right.set_xticks(range(0, 201, 50))
    fig.text(0.05, 0.065, "Dashed line shows perfect calibration. Whiskers show paired 95% "
             "bootstrap intervals using whole weeks.", color=muted, size=10)
    fig.text(0.95, 0.065, "SIMULATED DATA", color=teal, weight="bold", size=9, ha="right")
    fig.savefig(OUT / "decision.png", dpi=145, metadata={"Software": "Matplotlib"})
    plt.close(fig)


def main():
    if not __debug__:
        raise RuntimeError("Enable Python assertions to run the audits")
    OUT.mkdir(exist_ok=True)
    history = simulate()
    model, adjustment, forecasts = forecast(history)
    audit(history, model, adjustment, forecasts)
    y = history.peak[TEST:]
    curves = evaluate(y, forecasts)
    rules, totals = policy_replay(y, forecasts)
    intervals = paired_bootstrap(totals)
    sensitivity(y, forecasts["calibrated"], rules["economic"])
    export_ledger(history, model, adjustment, forecasts, rules, totals["economic"])
    draw(curves, intervals, y[rules["economic"]].sum(), y.sum())
    print((OUT / "policies.csv").read_text(encoding="utf-8"))
    print("Passed feature, cutoff, leakage, policy reconciliation and weekly block checks.")


if __name__ == "__main__":
    main()
