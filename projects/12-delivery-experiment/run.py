"""Matched route experiment. All quantities and bids are fictional."""
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "results"
OUT.mkdir(exist_ok=True)
DELIVERIES = 200
SAVING = 8.00
NOTICE_COST = 0.06
EFFECT = 0.018
PAIRS = 60
TRIALS = 2500
CRITICAL = 2.001  # two-sided t critical, 59 df


def simulate(rng, repetitions, effect, pairs=PAIRS):
    # Matched routes share a neighborhood risk but have independent residual risks.
    shared = rng.uniform(0.07, 0.16, (repetitions, pairs, 1))
    base = shared + rng.uniform(-0.022, 0.022, (repetitions, pairs, 2))
    treatment = rng.integers(2, size=(repetitions, pairs))
    assigned = treatment[:, :, None] == np.arange(2)
    risk = base - effect * assigned
    assert risk.min() > 0 and risk.max() < 1
    outcomes = rng.binomial(DELIVERIES, risk)
    controls = np.where(assigned, 0, outcomes).sum(axis=2)
    treated = np.where(assigned, outcomes, 0).sum(axis=2)
    return controls, treated, treatment


def summarize(differences):
    estimate = differences.mean(axis=1)
    margin = CRITICAL * differences.std(axis=1, ddof=1) / np.sqrt(PAIRS)
    return estimate, estimate - margin, estimate + margin


def main():
    # Size for a prespecified 1.8 percentage-point reduction, 80% target power.
    pilot_c, pilot_t, _ = simulate(np.random.default_rng(442), 3000, EFFECT)
    sigma = ((pilot_c - pilot_t) / DELIVERIES).std(ddof=1)
    planned = int(np.ceil(((1.96 + 0.842) * sigma / EFFECT) ** 2))
    assert planned <= PAIRS
    rng = np.random.default_rng(142)
    control, treated, assignment = simulate(rng, 1, EFFECT)
    paired = (control - treated) / DELIVERIES
    estimate, low, high = [x.item() for x in summarize(paired)]
    signs = rng.choice([-1, 1], size=(24999, PAIRS))
    more_extreme = (np.abs(signs @ (control - treated)[0]) >= abs((control - treated).sum()))
    p_value = (1 + more_extreme.sum()) / (1 + len(signs))
    trials = pd.DataFrame({"pair": np.arange(PAIRS), "treated_route_index": assignment[0],
                           "control_failed": control[0], "treated_failed": treated[0],
                           "drops_per_route": DELIVERIES})
    trials.to_csv(OUT / "route_pairs.csv", index=False)
    calibration = []
    for effect in (0, 0.0075, 0.012, EFFECT, 0.028):
        c, t, _ = simulate(rng, TRIALS, effect)
        est, lo, hi = summarize((c - t) / DELIVERIES)
        calibration.append(dict(effect_pp=100 * effect, estimate_pp=100 * est.mean(),
                                reject_zero=((lo > 0) | (hi < 0)).mean(),
                                approve=(lo * SAVING > NOTICE_COST).mean(),
                                coverage=((lo <= effect) & (hi >= effect)).mean()))
    calibration = pd.DataFrame(calibration)
    assert (calibration.estimate_pp - calibration.effect_pp).abs().max() < 0.1
    assert calibration.coverage.between(0.92, 0.98).all()
    calibration.to_csv(OUT / "calibration.csv", index=False, float_format="%.6f")
    per_1000 = (SAVING * np.array([estimate, low, high]) - NOTICE_COST) * 1000
    summary = dict(planned_pairs=planned, simulated_pairs=PAIRS, reduction_pp=100 * estimate,
                   low_pp=100 * low, high_pp=100 * high, randomization_p=p_value,
                   value_per_1000=per_1000[0], low_value=per_1000[1], high_value=per_1000[2])
    pd.DataFrame([summary]).to_csv(OUT / "decision.csv", index=False, float_format="%.6f")
    print(summary)
    print(calibration.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
