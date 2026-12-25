"""Budgeted heavy-key splitting for a many-to-many join on simulated workers."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent / "results"


def write(name, columns, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns.split())
        writer.writerows(rows)

WORKERS, KEYS, ROWS, SAMPLE, RUNS = 16, 48, 8192, 256, 24
K = np.arange(KEYS)
SCENARIOS = ("uniform", "stable", "rotating")
RULES = ("ordinary", "uniform_split", "uniform_balanced", "prior", "sample_cyclic", "sample_balanced")


def minimax(counts, sizes):
    """Smallest feasible maximum estimated output from any ONE shard."""
    pairs = counts * sizes
    budget = 2*sizes.sum()

    def required(limit):
        return np.maximum(1, (pairs+limit-1)//limit)

    def feasible(parts):
        return max(parts) <= WORKERS and parts @ sizes <= budget

    low, high = 1, int(max(pairs))
    while low < high:
        mid = (low+high)//2
        if feasible(required(mid)):
            high = mid
        else:
            low = mid+1
    assert feasible(required(low)) and (low == 1 or not feasible(required(low-1)))
    return required(low), low


def place(parts, counts, sizes, balance):
    worker = np.full((KEYS, WORKERS), -1)
    used = np.zeros((KEYS, WORKERS), dtype=bool)
    load = np.zeros(WORKERS, dtype=np.int64)
    tasks = [(-int((counts[k]*sizes[k]+n-1)//n), k, s)
             for k, n in enumerate(parts) for s in range(n)]
    for negative, k, s in sorted(tasks):
        if balance:
            w = int(np.argmin(np.where(used[k], np.iinfo(np.int64).max, load)))
        else:
            w = (5*k + 7*s) % WORKERS
        assert not used[k,w]
        worker[k,s] = w
        used[k,w] = True
        load[w] -= negative
    assert np.array_equal(used.sum(axis=1),parts)
    return worker, used


def execute(keys, sizes, plan, oracle):
    counts, parts, balance = plan
    worker, copies = place(parts,counts,sizes,balance)
    left = np.arange(len(keys))
    owner = worker[keys, left % parts[keys]]
    # Materialize worker-local catalogs. Enumerate every joined pair in left ID order.
    right_count = copies * sizes[:,None]
    multiplicity = right_count[keys,owner]
    local_left = np.repeat(left, multiplicity)
    offset = np.cumsum(sizes)-sizes
    within = np.arange(len(local_left))-np.repeat(np.cumsum(multiplicity)-multiplicity, multiplicity)
    local_right = offset[keys[local_left]] + within
    assert np.array_equal(oracle[0],local_left) and np.array_equal(oracle[1],local_right)
    outputs = np.bincount(owner[local_left], minlength=WORKERS)
    assert int(right_count.sum()) <= 2*sizes.sum()
    assert outputs.sum() == len(oracle[0])
    return outputs, int(right_count.sum())


def trial(rng, scenario, trial_id):
    sizes = rng.integers(2,11,KEYS)
    # Three busy keys collide on the same ordinary worker. Rotate their location by trial.
    first = rng.integers(0,16)
    hot = first + np.arange(3)*16
    shifted = (first+5) % 16 + np.arange(3)*16

    def sample(indices):
        weights = np.ones(KEYS)
        if scenario != "uniform":
            weights[indices] = [28,14,8]
        return rng.choice(KEYS, ROWS, p=weights/weights.sum())

    previous = sample(hot)
    keys = sample(shifted if scenario == "rotating" else hot)
    observed = np.bincount(rng.choice(keys, SAMPLE, replace=False), minlength=KEYS)
    past = np.bincount(previous, minlength=KEYS)
    prior, _ = minimax(past, sizes)
    now, target = minimax(observed, sizes)
    fixed = np.full(KEYS,2)
    plans = [(past, np.ones(KEYS,dtype=int), False), (observed, fixed, False), (observed, fixed, True),
             (past, prior, True), (observed, now, False), (observed, now, True)]
    # Independent exhaustive equality join. No placement or sampling enters this computation.
    oracle = np.nonzero(keys[:, None] == np.repeat(K,sizes)[None, :])
    ledger, shard_log = [], []
    for rule, plan in zip(RULES,plans,strict=True):
        outputs, copied = execute(keys,sizes,plan,oracle)
        if rule in ("uniform_split","uniform_balanced"):
            assert copied == 2*sizes.sum()
        ratio = float(max(outputs)/outputs.mean())
        ledger.append((scenario,trial_id,rule,len(oracle[0]),int(sizes.sum()),copied,
                       max(outputs),round(ratio,6),*outputs))
    if trial_id == 0:
        for k in K:
            shard_log.append((scenario,k,sizes[k],past[k],observed[k],(keys==k).sum(),
                              prior[k],now[k],target))
    return ledger, shard_log


def summarize(rows):
    rng = np.random.default_rng(32002)
    table = []
    for scenario in SCENARIOS:
        # Resample entire trials, preserving common inputs across routing rules.
        batches = rng.integers(0,RUNS,(4000,RUNS))
        data = {rule: np.array([r[4:8] for r in rows if r[0]==scenario and r[2]==rule])
                for rule in RULES}
        for rule, a in data.items():
            diff = data["uniform_split"][:,2]-a[:,2]
            lo, hi = np.quantile(diff[batches].mean(axis=1), [.025,.975])
            matched = data["uniform_balanced"][:,2]-a[:,2]
            low, high = np.quantile(matched[batches].mean(axis=1), [.025,.975])
            table.append((scenario,rule,round(a[:,3].mean(),3),round(a[:,2].mean(),2),
                          round((a[:,1]/a[:,0]).mean(),3),round(diff.mean(),2),
                          round(lo,2),round(hi,2),int(sum(diff>0)),
                          round(matched.mean(),2),round(low,2),round(high,2),int(sum(matched>0))))
    return table

INK, TEAL, BLUE, RUST, MUTED = "#152D42", "#04786C", "#3673A1", "#B55531", "#536679"


def figure(section, headline, subtitle):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK,
                         "text.parse_math": False, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.spines.bottom": False, "axes.spines.left": False,
                         "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK,
                         "xtick.major.size": 0, "ytick.major.size": 0, "axes.axisbelow": True,
                         "grid.color": "#DFE6E9", "axes.titlecolor": INK, "axes.titleweight": "bold",
                         "axes.titlelocation": "left", "axes.titlesize": 12, "axes.titlepad": 15})
    fig = plt.figure(figsize=(13.5, 6.8), facecolor="white")
    fig.text(.045, .929, section, color=TEAL, weight="bold")
    fig.text(.955, .929, "SYNTHETIC DATA", color=TEAL, ha="right", size=10, weight="bold")
    fig.text(.045, .838, headline, size=19, weight="bold")
    fig.text(.045, .771, subtitle, size=12, color=MUTED)
    return fig


def save(fig, note):
    fig.text(.045, .052, note, size=10.5, color=MUTED)
    fig.savefig(OUT / "decision.png", dpi=135, metadata={"Software": "Matplotlib"})
    plt.close(fig)


def draw(summary):
    fig = figure("32    /    JOIN SKEW", "Can a small sample reveal which keys need more workers?",
                 "Fixed plans split each key in two. All balanced plans assign shards to the least loaded eligible worker.")
    labels = ["Ordinary", "Fixed + cyclic", "Fixed + balance", "Prior + balance",
              "Sample + cyclic", "Sample + balance"]
    for j, scenario in enumerate(("stable","rotating")):
        ax = fig.add_axes([.178 + j*.465,.232,.285,.405])
        ax.set_title(["Busy keys stay put", "Busy keys rotate"][j])
        values = [r[2] for r in summary if r[0] == scenario]
        ax.barh(range(len(labels)),values,height=.55,color=[BLUE,BLUE,BLUE,RUST,BLUE,TEAL])
        for i,v in enumerate(values):
            ax.text(v+.13,i,f"{v:.3f}×",weight="bold",va="center",size=10)
        ax.set_yticks(range(len(labels)),labels)
        ax.axvline(1,ls="--",color=MUTED,lw=1)
        ax.grid(axis="x")
        ax.set(xlim=(0,11.5),ylim=(len(labels)-.4,-.6),xlabel="Peak output / average worker output")
    save(fig, "Shorter bars mean a more even join. The dashed line marks perfect balance. Means use 24 paired trials per scenario.")


def main():
    rng = np.random.default_rng(32001)
    rows, details = [], []
    for scenario in SCENARIOS:
        for i in range(RUNS):
            result, example = trial(rng,scenario,i)
            rows.extend(result)
            details.extend(example)
    summary = summarize(rows)
    write("workers.csv","scenario trial rule pairs original_right routed_right peak_pairs ratio "
          + " ".join(f"worker_{i}" for i in range(WORKERS)), rows)
    write("sample.csv","scenario key right_rows prior_count sample_count current_count "
          "prior_parts sample_parts min_sample_limit",details)
    write("comparison.csv","scenario rule peak_to_mean mean_peak_pairs replication "
          "fewer_peak_pairs_vs_split lower95 upper95 wins fewer_peak_pairs_vs_uniform_balanced "
          "balanced_lower95 balanced_upper95 balanced_wins",summary)
    draw(summary)
    print((OUT / "comparison.csv").read_text(encoding="utf-8"))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable verification")
    OUT.mkdir(exist_ok=True)
    main()
