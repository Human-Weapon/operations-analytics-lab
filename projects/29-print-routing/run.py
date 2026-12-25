"""Evaluate a proposed print assignment rule using only logged provider outcomes."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


OUT = Path(__file__).resolve().parent / "results"
INK, TEAL, RUST, DIM, RULE = "#132E45", "#00776D", "#B04B26", "#516679", "#D8E2E7"


def save(name, header, rows):
    with (OUT / (name + ".csv")).open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header.split())
        for row in rows:
            writer.writerow([round(float(x), 7) if isinstance(x, (float, np.floating)) else x
                             for x in row])


def page(kicker, title, subtitle):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK,
                         "axes.labelcolor": DIM, "axes.titlecolor": INK, "axes.titleweight": "bold",
                         "axes.spines.top": False, "axes.spines.bottom": False,
                         "axes.spines.right": False, "axes.spines.left": False,
                         "xtick.color": DIM, "ytick.color": DIM, "xtick.major.size": 0,
                         "ytick.major.size": 0, "text.parse_math": False})
    fig = plt.figure(figsize=(13.8, 6.9), facecolor="white")
    fig.text(.05, .922, kicker.upper(), color=TEAL, weight="bold")
    fig.text(.95, .922, "SIMULATED DATA", color=TEAL, weight="bold", ha="right", size=10)
    fig.text(.05, .832, title, weight="bold", size=20)
    fig.text(.05, .765, subtitle, color=DIM, size=12)
    return fig


def finish(fig, note):
    fig.text(.05, .054, note, color=DIM, size=10.5)
    fig.savefig(OUT / "decision.png", dpi=145, metadata={"Software": "Matplotlib"})
    plt.close(fig)


N, SETUP = 9000, 4800
PROFILES = np.array([[s, f, r] for s in (0, 1) for f in (0, 1) for r in (0, 1)])
BULK, FINISH, DISTANT = PROFILES.T
# The proposed rule, declared before observing any costs.
PROPOSED = np.where(FINISH, 2, np.where(BULK, 1, 0))
OLD = np.where(DISTANT, 1, 0)
SPLIT = np.array([.24, .12, .09, .08, .15, .14, .10, .08])
METHODS = ("matched_only", "direct", "inverse", "doubly_robust")


def market():
    # Each delay adds a $30 customer credit paid by the shop on top of printing and freight.
    price = np.column_stack((800 + 850*BULK + 480*FINISH + 300*DISTANT,
                             1050 + 500*BULK + 370*FINISH,
                             1280 + 680*BULK + 80*FINISH + 110*DISTANT))
    delay = np.column_stack((.05 + .11*BULK + .10*FINISH + .08*DISTANT,
                             .08 + .12*FINISH + .05*(1-DISTANT),
                             .09 - .06*FINISH + .02*DISTANT))
    return price, delay


def logging_policy(explore):
    return (1-explore)*np.eye(3)[OLD] + explore/3


def check_support(prob):
    assert np.allclose(prob.sum(axis=1), 1) and (prob >= 0).all()
    if np.any(prob[np.arange(8), PROPOSED] <= 0):
        raise ValueError("Unsupported proposal for a possible job profile")


def observe(rng, prob):
    x = rng.choice(8, N, p=SPLIT)
    row = np.arange(N)
    a = (rng.random((N, 1)) > prob[x].cumsum(axis=1)[:, :2]).sum(axis=1)
    price, delay = market()
    cents = price[x, a] + 3000*(rng.random(N) < delay[x, a]) + rng.integers(-80, 81, N)
    return x, a, cents, row % 5


def predict(x, a, cost, folds):
    """Deliberately simple additive provider effects. Exclude each scored fold."""
    assert np.all((a >= 0) & (a < 3))
    # Only 24 distinct feature rows. Fit weighted least squares on training cells.
    cell = 3*x + a
    features = np.column_stack((np.ones(24), PROFILES.repeat(3, axis=0),
                                np.arange(24)%3 == 1, np.arange(24)%3 == 2))
    estimate = np.empty(len(x))
    for k in range(5):
        train = folds != k
        mass = np.bincount(cell[train], minlength=24)
        sums = np.bincount(cell[train], weights=cost[train], minlength=24)
        beta = np.linalg.solve(features.T @ (mass[:, None]*features), features.T @ sums)
        estimate[~train] = (features @ beta)[(3*x + PROPOSED[x])[~train]]
    return estimate


def evaluate(log, prob):
    check_support(prob)
    x, a, cents, folds = log
    cost = cents / 100
    hit = a == PROPOSED[x]
    w = hit / prob[x, PROPOSED[x]]
    prediction = predict(x, a, cost, folds)
    # Each job contributes its own logged cost to the baseline.
    corrected = prediction + w*(cost-prediction)
    savings = cost - corrected
    est = cost.mean() - np.array([cost[hit].mean(), prediction.mean(), (w*cost).mean(), corrected.mean()])
    se = savings.std(ddof=1)/np.sqrt(N)
    assert abs(100*est[-1] - np.mean(cents-100*corrected)) < 1e-8
    assert np.allclose(corrected[~hit], prediction[~hit])
    return est, w, prediction, savings, se


def oracle(prob):
    price, late = market()
    expected = price/100 + 30*late
    by_profile = (expected*prob).sum(axis=1) - expected[np.arange(8), PROPOSED]
    return SPLIT @ by_profile


def plot(summary, values):
    fig = page("Print fulfillment   /   Offline policy evaluation", "Sparse exploration makes a routing change harder to price",
               "9,000 jobs per log   ·   Three providers   ·   Savings per job before the fixed switching cost")
    ax = fig.add_axes([.184, .26, .32, .385])
    ax.set_title("Base log vs. known expected savings", loc="left", pad=14, size=12)
    actual = summary[0][1]
    ax.axvline(actual, color=INK, ls="--", lw=1.2, zorder=.8)
    ax.axvline(0, color=RULE, lw=1)
    for i, z in enumerate(summary[0][2:6]):
        ax.scatter(z, i, color=TEAL if i == 3 else DIM, s=70)
        ax.text(z+.16, i, f"{z:+.2f}", va="center", weight="bold")
    ax.set_yticks(range(4), ["Matched jobs", "Cost model", "Inverse weights", "Doubly robust"])
    ax.set(xlim=(min(0, min(summary[0][2:6]))-.2, max(summary[0][2:6])+.75),
           ylim=(3.6, -.6), xlabel="USD saved per job")
    ax = fig.add_axes([.652, .26, .285, .385])
    ax.set_title("Error across 200 new logs per setting", loc="left", pad=14, size=12)
    ax.axvline(0, color=INK, lw=1.1, ls="--")
    for i, errors in enumerate(values):
        bars, _, _ = ax.hist(errors, bins=np.linspace(-3, 3, 61), color=[RUST, TEAL][i],
                             alpha=.77, label=["Sparse", "Base"][i])
        assert bars.sum() == len(errors)
    ax.set(xlabel="Doubly robust estimate minus truth, USD", ylabel="Logs")
    ax.legend(loc="upper right", frameon=False)
    finish(fig, "The simulator reveals expected savings only for auditing. Each historical log records one selected provider and one observed cost per job.")


def main():
    rng = np.random.default_rng(29071)
    summaries, draws, repeat_errors, uncertainty = [], [], [], []
    save("profiles", "id bulk finish distant prior_probability incumbent proposed",
         ((i, *p, SPLIT[i], OLD[i], PROPOSED[i]) for i, p in enumerate(PROFILES)))
    for label, explore in [("base", .36), ("sparse", .03)]:
        prob = logging_policy(explore)
        log = observe(rng, prob)
        est, w, pred, scores, se = evaluate(log, prob)
        x, a, cost, folds = log
        expected = oracle(prob)
        save(label + "_log", "job profile fold provider p0 p1 p2 cost_cents proposed weight direct_usd dr_saving_usd",
             ((i, k, folds[i], a[i], *prob[k], cost[i], PROPOSED[k], w[i], pred[i], scores[i])
              for i, k in enumerate(x)))
        effective = w.sum()**2 / (w @ w)
        lo, hi = est[-1]-1.96*se, est[-1]+1.96*se
        summaries.append((label, expected, *est, w.max(), effective, lo, hi,
                          est[-1]*N - SETUP, lo*N - SETUP))
        errors = []
        for rep in range(200):
            vals, _, _, _, stderr = evaluate(observe(rng, prob), prob)
            err = vals - expected
            errors.append(err)
            draws.append((label, rep, *err, int(abs(err[-1]) <= 1.96*stderr)))
        errors = np.asarray(errors)
        repeat_errors.append(errors[:, -1])
        for name, err in zip(METHODS, errors.T):
            uncertainty.append((label, name, err.mean(), np.sqrt(np.mean(err**2))))
    save("evaluation", "log oracle " + " ".join(METHODS) +
         " max_weight effective_n dr_low dr_high net_usd low_net_usd", summaries)
    save("replications", "log rep " + " ".join(METHODS) + " dr_covers", draws)
    save("errors", "log method bias_usd rmse_usd", uncertainty)
    # Exhaustively average a deliberately wrong cost prediction over each logged action.
    prob = logging_policy(.36)
    price, late = market()
    costs = price/100 + 30*late
    for i, action in enumerate(PROPOSED):
        estimates = 40 + (np.arange(3) == action)*(costs[i]-40)/prob[i, action]
        assert np.isclose(prob[i] @ estimates, costs[i, action])
    try:
        check_support(logging_policy(0))
    except ValueError:
        pass
    else:
        raise AssertionError("No exploration should block full-policy evaluation")
    print((OUT / "evaluation.csv").read_text(encoding="utf-8"))
    print("DR error ranges", [(min(v), max(v)) for v in repeat_errors])
    plot(summaries, repeat_errors[::-1])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions to run this audit")
    OUT.mkdir(exist_ok=True)
    main()
