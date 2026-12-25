"""Forecast accepted B2B quotes with cancellation as a competing event."""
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


SEGMENTS = ["Repeat", "Custom"]
DAYS = np.arange(1, 31)
LANDMARK = 7
METHODS = ["pending_lost", "cancel_censored", "competing", "oracle"]


def rates(s):
    # Mutually exclusive daily outcomes, conditional on still being open.
    win = np.where(DAYS <= 10, [.055, .022][s], [.028, .036][s])
    cancel = np.where(DAYS <= 15, [.012, .050][s], [.022, .034][s])
    return win, cancel


def generate(rng, n, s):
    win, cancel = rates(s)
    draws = rng.random((n, len(DAYS)))
    first = np.where(draws < win + cancel, DAYS, 31).min(axis=1)
    index = np.minimum(first, 30)-1
    accepted = draws[np.arange(n), index] < win[index]
    state = np.where(first == 31, "open", np.where(accepted, "accepted", "canceled"))
    return first, state


def observe(first, state, follow):
    return np.minimum(first, follow), np.where(first <= follow, state, "open")


def counts(day, state):
    """Daily risk sets include quotes censored at the end of that day."""
    events = np.stack([np.bincount(day[state == k], minlength=31)[1:]
                       for k in ("accepted", "canceled", "open")])
    at_risk = events.sum(axis=0)[::-1].cumsum()[::-1]
    assert at_risk[0] == len(day) and np.all(at_risk > 0)
    return at_risk, *events


def estimate(day, state):
    risk, win, cancel, censored = counts(day, state)
    survival = np.r_[1., np.cumprod(1 - (win+cancel)/risk)]
    accept = np.r_[0., np.cumsum(survival[:-1]*win/risk)]
    reject = np.r_[0., np.cumsum(survival[:-1]*cancel/risk)]
    assert np.allclose(survival+accept+reject, 1)
    assert np.all(np.diff(accept) >= 0) and np.all(np.diff(reject) >= 0)
    j = LANDMARK
    pending_lost = win[j:].sum()/risk[j]
    cancel_censored = 1 - np.prod(1-win[j:]/risk[j:])
    competing = (accept[-1]-accept[j])/survival[j]
    # Rebuild the conditional probability with a backward recursion.
    value = 0.
    for r, a, c in reversed(list(zip(risk[j:], win[j:], cancel[j:]))):
        value = (a + (r-a-c)*value)/r
    assert abs(value-competing) < 1e-12
    return (pending_lost, cancel_censored, competing), np.column_stack(
        (DAYS, risk, win, cancel, censored, survival[1:], accept[1:], reject[1:]))


def truth(s):
    win, cancel = rates(s)
    chance, live = 0., 1.
    for a, c in zip(win[LANDMARK:], cancel[LANDMARK:]):
        chance += live * a
        live *= 1-a-c
    return chance


def plot(curves, slots, actual):
    fig = page("Production capacity   /   Competing risks", "Which open quotes will turn into production orders?",
               "Each accepted quote needs one slot   ·   Decisions at the end of day 7   ·   Production bookings through day 30")
    ax = fig.add_axes([.085, .26, .36, .38])
    ax.set_title("Custom quotes since issue", loc="left", pad=13, size=12)
    x = np.arange(31)
    for col, label, color in [(5, "Open", DIM), (6, "Accepted", TEAL), (7, "Canceled", RUST)]:
        ax.step(x, np.r_[int(col == 5), curves[1][:, col]]*100, where="post", color=color, label=label, lw=2)
    ax.axvline(7, color=DIM, ls="--", lw=1)
    ax.set(xlim=(0, 30), ylim=(0, 102), xlabel="Days since issue")
    ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.legend(ncol=3, loc="center", bbox_to_anchor=(.5, -.38), frameon=False, fontsize=10)
    ax = fig.add_axes([.665, .26, .265, .38])
    ax.set_title("Slots forecast for the test cohort", loc="left", pad=13, size=12)
    ax.barh(range(3), slots[:3], height=.48, color=[DIM, RUST, TEAL])
    ax.set_yticks(range(3), ["Pending as lost", "Censor cancellations", "Competing risks"])
    ax.set(ylim=(2.55, -.55), xlim=(0, max(slots)*1.17), xlabel="Expected bookings, rounded to slots")
    for i, n in enumerate(slots[:3]):
        ax.text(n-48, i, f"{n:,}", va="center", ha="right", color="white", weight="bold")
    ax.axvline(actual, ls="--", color=INK, lw=1.4)
    finish(fig, f"Dashed lines mark the planning day on the left and the {actual:,} observed test bookings on the right. Test outcomes stay hidden during fitting.")


def booking_draws(rng, day, state, size):
    """Resample whole quote histories, then simulate the open cohort's decisions."""
    _, a, c, lost = counts(day, state)
    cells = np.stack([a, c, lost]).ravel()
    sampled = rng.multinomial(len(day), cells/len(day), 4000).reshape(-1, 3, 30)
    risk = np.cumsum(sampled.sum(axis=1)[:, ::-1], axis=1)[:, ::-1]
    assert np.all(risk > 0)
    p = np.zeros(len(risk))
    for j in range(29, LANDMARK-1, -1):
        accept = sampled[:, 0, j] / risk[:, j]
        cancel = sampled[:, 1, j] / risk[:, j]
        p = accept + (1-accept-cancel)*p
    return rng.binomial(size, p)


def main():
    rng = np.random.default_rng(28031)
    bootstrap = np.random.default_rng(28032)
    draws = np.zeros(4000, dtype=int)
    history, risk_rows, curves, scores, future = [], [], [], [], []
    for s, label in enumerate(SEGMENTS):
        first, state = generate(rng, 4200, s)
        follow = rng.integers(1, 43, len(first)).clip(max=30)
        t, observed = observe(first, state, follow)
        history.extend((label, i, n, d, o) for i, (n, d, o) in enumerate(zip(follow, t, observed)))
        estimates, curve = estimate(t, observed)
        curves.append(curve)
        risk_rows.extend((label, *map(int, row[:5]), *row[5:]) for row in curve)
        # Intentional failure of independent censoring. Early loss of future wins.
        biased = np.where((state == "accepted") & (first > 7) & (rng.random(len(first)) < .65),
                          np.minimum(8, follow), follow)
        stress = estimate(*observe(first, state, biased))[0][-1]
        probs = [*estimates, truth(s), stress]
        test_day, test_state = generate(rng, 1750, s)
        keep = test_day > LANDMARK
        draws += booking_draws(bootstrap, t, observed, keep.sum())
        y = test_state[keep] == "accepted"
        future.extend((label, i, min(30, test_day[i]), test_state[i]) for i in np.flatnonzero(keep))
        for method, p in zip(METHODS + ["informative_loss"], probs):
            scores.append((label, method, len(y), y.sum(), p, len(y)*p, p-truth(s), np.mean((y-p)**2)))
        # With complete follow-up, cumulative incidence must equal the empirical fraction.
        complete = estimate(*observe(test_day, test_state, np.full(len(test_day), 30)))[0]
        assert np.isclose(complete[-1], y.mean()) and np.isclose(complete[0], y.mean())
        assert estimates[0] <= estimates[2] <= estimates[1]
        assert np.array_equal(observe(np.array([7, 8]), np.array(["accepted", "canceled"]),
                                      np.array([7, 7]))[1], ["accepted", "open"])
    save("history", "class id observation_limit last_day state", history)
    save("open_at_seven", "class id final_day final_state", future)
    save("curves", "class day at_risk won canceled censored p_open p_won p_canceled", risk_rows)
    save("forecasts", "class method open_test actual probability expected error_vs_truth brier", scores)
    n = len(future)
    actual = sum(r[-1] == "accepted" for r in future)
    rows = []
    for method in METHODS + ["informative_loss"]:
        group = [r for r in scores if r[1] == method]
        expected = sum(r[5] for r in group)
        slots = round(expected)
        rows.append((method, n, actual, expected, slots, slots-actual, sum(r[-1]*r[2] for r in group)/n))
    save("capacity", "method eligible actual expected slots excess_slots brier", rows)
    save("draws", "draw accepted", enumerate(draws))
    plans = []
    for slots in (rows[2][4], int(np.quantile(draws, .95, method="inverted_cdf"))):
        plans.append((slots, np.mean(draws > slots), np.maximum(slots-draws, 0).mean(),
                      np.maximum(draws-slots, 0).mean()))
    save("reserves", "slots shortfall_probability mean_idle mean_short", plans)
    print((OUT / "reserves.csv").read_text(encoding="utf-8"))
    plot(curves, [r[4] for r in rows], actual)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions to run this audit")
    OUT.mkdir(exist_ok=True)
    main()
