"""Paired discrete-event experiment for a single-shift dispatch operation."""
from pathlib import Path

import numpy as np
import pandas as pd
import simpy

OUT = Path(__file__).resolve().parent / "results"
OUT.mkdir(exist_ok=True)
DAYS = 72
SHIFT = 480
# Pickers, packers, pack-time multiplier, incremental fixed cost, cost per order
POLICIES = {
    "Current": (4, 2, 1.00, 0, 0),
    "Extra picker": (5, 2, 1.00, 184, 0),
    "Extra packer": (4, 3, 1.00, 184, 0),
    "Pre-sort": (4, 2, 0.83, 32, 0.19),
}


def orders_for_day(day, demand):
    rng = np.random.default_rng(71500 + day)
    count = rng.poisson(320 * demand)
    # Morning rush and a second wave. Each policy sees identical order attributes.
    arrivals = np.sort(np.r_[rng.uniform(0, 390, count * 3 // 4),
                             rng.normal(240, 36, count - count * 3 // 4).clip(0, 390)])
    lines = 1 + rng.poisson(2.7, count)
    pick = (1.1 + 0.71 * lines) * rng.lognormal(-0.08, 0.4, count)
    pack = (1.2 + 0.35 * lines) * rng.lognormal(-0.08, 0.4, count)
    return np.column_stack([arrivals, pick, pack])


def simulate(orders, policy):
    pickers, packers, multiplier, fixed, variable = POLICIES[policy]
    env = simpy.Environment()
    pick = simpy.Resource(env, capacity=pickers)
    pack = simpy.Resource(env, capacity=packers)
    history = []

    def process(arrival, pick_time, pack_time):
        yield env.timeout(arrival)
        with pick.request() as req:
            yield req
            pick_start = env.now
            yield env.timeout(pick_time)
        ready = env.now
        with pack.request() as req:
            yield req
            pack_start = env.now
            yield env.timeout(pack_time * multiplier)
        history.append((arrival, pick_start, ready, pack_start, env.now))

    for order in orders:
        env.process(process(*order))
    env.run()
    log = np.asarray(history)
    assert len(log) == len(orders) and (np.diff(log, axis=1) >= 0).all()
    lead = log[:, 4] - log[:, 0]
    late = int((lead > 90).sum())
    # Pool-level overtime: the whole stage stays until its last job is finished.
    overtime = sum(max(0, log[:, col].max() - SHIFT) * staff
                   for col, staff in [(2, pickers), (4, packers)]) / 60
    return dict(orders=len(log), late=late, late_pct=100 * late / len(log),
                p90_min=np.percentile(lead, 90), pick_wait=(log[:, 1]-log[:, 0]).mean(),
                pack_wait=(log[:, 3]-log[:, 2]).mean(), overtime_h=overtime,
                cost_usd=6 * late + 34.5 * overtime + fixed + variable * len(log))


def main():
    assert simulate(np.array([[0, 3, 4]]), "Current")["p90_min"] == 7
    assert simulate(np.array([[0, 40, 51]]), "Current")["late"] == 1
    rows = []
    for load, scale in (("Normal", 1.0), ("Surge", 1.25)):
        for day in range(DAYS):
            orders = orders_for_day(day, scale)
            if day == 0 and load == "Normal":
                sample = pd.DataFrame(orders, columns=["release_min", "pick_min", "pack_min"])
                sample.to_csv(OUT / "example_day.csv", index=False, float_format="%.6f")
            for policy in POLICIES:
                rows.append(dict(load=load, day=day, policy=policy, **simulate(orders, policy)))
    daily = pd.DataFrame(rows)
    assert daily.groupby(["day", "load"]).orders.nunique().max() == 1
    daily.to_csv(OUT / "days.csv", index=False, float_format="%.6f")
    stats = []
    rng = np.random.default_rng(1002)
    for load, group in daily.groupby("load"):
        reference = group[group.policy == "Current"].set_index("day")
        draws = rng.integers(0, DAYS, size=(4000, DAYS))
        for name, policy in group.groupby("policy", sort=False):
            policy = policy.set_index("day")
            paired = (reference.cost_usd - policy.cost_usd).to_numpy()
            low, high = np.quantile(paired[draws].mean(axis=1), [0.025, 0.975])
            stats.append(dict(load=load, policy=name, **policy.mean(numeric_only=True).to_dict(),
                              saved_usd=paired.mean(), low=low, high=high))
    result = pd.DataFrame(stats)
    assert (result.low <= result.high).all()
    assert np.isfinite(result.select_dtypes("number")).all().all()
    result.to_csv(OUT / "policies.csv", index=False, float_format="%.4f")
    print(result.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
