"""Bayesian acquisition of returned parts with optional paid history reports."""
import csv
from itertools import product
from math import comb
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


OUT = Path(__file__).resolve().parent / "results"
SIZE = (14, 16)
ASK = (1060, 1180)
FEES = (40, 48)
YIELD = ((.35, .89), (.38, .92))
GREEN = ((.18, .84), (.24, .80))
STATES = tuple(product((0, 1), repeat=2))
PRIOR = np.array([.36, .14, .15, .35])
DEMAND = ((17, .72), (23, .28))
ORDERS = ((), (0,), (1,), (0, 1))
LABELS = ("neither", "A", "B", "both")
ROOT = (-1, -1)  # -1 unobserved, 0 amber, 1 green


def save(name, fields, rows):
    with (OUT/name).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields.split())
        for row in rows:
            w.writerow([round(float(x), 6) if isinstance(x, (float, np.floating)) else x for x in row])


def mass(n, p):
    result = np.array([comb(n, g)*p**g*(1-p)**(n-g) for g in range(n+1)])
    assert abs(result.sum()-1) < 1e-10
    return result


def contribution():
    # Values relative to fulfilling all demand with new units.
    values = np.zeros((4, 4))
    for z, state in enumerate(STATES):
        for a, lots in enumerate(ORDERS):
            pmf = np.ones(1)
            for i in lots:
                pmf = np.convolve(pmf, mass(SIZE[i], YIELD[i][state[i]]))
            good = np.arange(len(pmf))
            rejected = sum(SIZE[i] for i in lots) - good
            for demand, prob in DEMAND:
                gain = (145*np.minimum(good, demand) + 30*np.maximum(good-demand, 0)
                        + 6*rejected - sum(ASK[i] for i in lots))
                values[z, a] += prob * (pmf @ gain)
    return values


def likelihood(obs, signal=GREEN):
    like = np.ones(4)
    for i, report in enumerate(obs):
        if report != -1:
            p = np.array([signal[i][state[i]] for state in STATES])
            like *= p if report else 1-p
    return like


def learn(obs, prior=PRIOR, signal=GREEN):
    weights = prior * likelihood(obs, signal)
    return weights / weights.sum()


def add(obs, i, outcome):
    return tuple(outcome if j == i else old for j, old in enumerate(obs))


def solve(values, prior=PRIOR, fees=FEES, signal=GREEN):
    policy, nodes = {}, {}
    def visit(obs):
        if obs in nodes:
            return nodes[obs][0]
        posterior = learn(obs, prior, signal)
        action_values = posterior @ values
        buy = int(action_values.argmax())
        choices = [(action_values[buy], "stop")]
        for i in range(2):
            if obs[i] != -1:
                continue
            p = posterior @ np.array([signal[i][state[i]] for state in STATES])
            value = ((1-p)*visit(add(obs,i,0)) + p*visit(add(obs,i,1)) - fees[i])
            choices.append((value, "AB"[i]))
        best, decision = max(choices, key=lambda x: round(x[0], 9))
        policy[obs] = (decision, buy)
        nodes[obs] = (best, action_values[buy], buy, posterior, {name:v for v,name in choices})
        return best
    value = visit(ROOT)
    return value, policy, nodes


def fixed(values, reports, prior=PRIOR):
    # Commit to reports, then choose the lot(s) after reading the signals.
    return {obs: (next(("AB"[i] for i in reports if obs[i] == -1), "stop"),
                  int((learn(obs,prior) @ values).argmax()))
            for obs in product((-1,0,1), repeat=2)}


def execute(policy, reports):
    obs, read = ROOT, []
    while True:
        decision, action = policy[obs]
        if decision == "stop":
            return action, read
        i = "AB".index(decision)
        assert obs[i] == -1
        obs = add(obs, i, reports[i])
        read.append(i)


def evaluate(values, policy, prior=PRIOR, fees=FEES, signal=GREEN):
    # Direct sum over the complete state-report joint distribution.
    gross = expenses = reads = 0.
    shares = np.zeros(4)
    for events in STATES:
        action, purchased = execute(policy, events)
        joint = prior * likelihood(events, signal)
        gross += joint @ values[:,action]
        shares[action] += joint.sum()
        expenses += joint.sum()*sum(fees[i] for i in purchased)
        reads += joint.sum()*len(purchased)
    assert np.isclose(shares.sum(), 1)
    return gross-expenses, gross, expenses, reads, *shares


def exhaustive(values):
    # A branch can terminate with one purchase, or consult the remaining report
    # and specify one purchase for each result. Score all complete trees directly.
    branches = [(a,) for a in range(4)] + list(product(range(4), repeat=2))
    scores = list(PRIOR @ values)
    for first in range(2):
        second = 1-first
        for tree in product(branches, repeat=2):
            total = -FEES[first]
            for z, state in enumerate(STATES):
                probs = [GREEN[i][state[i]] for i in (0,1)]
                for outcomes in STATES:
                    branch = tree[outcomes[first]]
                    prob = PRIOR[z] * np.prod([p if o else 1-p for o,p in zip(outcomes, probs)])
                    a = branch[0] if len(branch)==1 else branch[outcomes[second]]
                    total += prob * (values[z,a] - FEES[second]*(len(branch)==2))
            scores.append(total)
    assert len(scores) == 804
    return max(scores)


def show(obs):
    return tuple({-1:"unseen", 0:"amber", 1:"green"}[x] for x in obs)


def draw(rows, fees):
    ink, teal, gray, grid = "#152D42", "#04786C", "#536679", "#DFE6E9"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink,
                        "axes.spines.top": False, "axes.spines.right": False,
                        "axes.spines.left": False, "axes.spines.bottom": False,
                        "xtick.color": gray, "ytick.color": ink, "axes.labelcolor": gray,
                        "xtick.major.size": 0, "ytick.major.size": 0})
    fig = plt.figure(figsize=(13,6.2),facecolor="white")
    fig.text(.05,.92,"REMANUFACTURING    /    SYNTHETIC LOT ACQUISITION",weight="bold",color=teal)
    fig.text(.05,.83,"Buy the second report only when the first is amber",weight="bold",size=20)
    fig.text(.05,.755,"Start with lot B. A green result settles the purchase. "
             "An amber result makes the report on lot A worth its fee.",size=11.5,color=gray)
    left = fig.add_axes([.171,.252,.31,.38])
    left.set_title("Net gain over buying without reports",color=ink,weight="bold",size=12,pad=16)
    left.set_axisbelow(True)
    left.axvline(0,color=gray,lw=1)
    left.grid(axis="x",color=grid)
    for i, row in enumerate(rows[1:]):
        x = row[1]-rows[0][1]
        color = teal if i == 3 else gray
        left.plot([0,x],[i,i],color=color,lw=2.5)
        left.scatter(x,i,color=color,s=53,zorder=3)
        left.text(x+(2 if x>=0 else -2),i,("+" if x >= 0 else "−")+f"${abs(x):.2f}",
                  va="center", ha="right" if x<0 else "left",color=color,weight="bold")
    left.set(xlim=(-26,47),ylim=(3.55,-.5),xlabel="Expected USD per decision")
    left.set_xticks([-20,0,20,40])
    left.set_yticks([0,1,2,3], ["A only", "B only", "Both up front", "Adaptive"])
    right = fig.add_axes([.59,.252,.355,.38])
    right.set_title("What if the price of report B changes?",color=ink,weight="bold",size=12,pad=16)
    right.set_axisbelow(True)
    right.grid(color=grid)
    price = np.array([r[0] for r in fees])
    advantage = np.array([r[2] for r in fees])
    right.plot(price, advantage, color=teal,lw=3)
    right.scatter([48],[advantage[48]],s=62,color=ink,zorder=4)
    right.annotate("Current fee",xy=(48,advantage[48]),xytext=(56,52), color=ink,weight="bold",
                   arrowprops={"arrowstyle":"->", "color":ink})
    right.set(xlim=(0,110),ylim=(-3,85),xlabel="Price of report B in USD",ylabel="Net gain in USD")
    right.set_xticks(range(0,101,20))
    fig.text(.05,.076,"Expected gains use all four quality states. Report A costs $40. "
             "The adaptive rule may stop before purchasing any information.",size=10,color=gray)
    fig.savefig(OUT/"decision.png",dpi=140,metadata={"Software":"Matplotlib"})
    plt.close(fig)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    OUT.mkdir(exist_ok=True)
    values = contribution()
    assert np.isclose(PRIOR.sum(),1) and np.isclose(sum(p for d,p in DEMAND),1)
    assert np.allclose(values[:,0],0)
    # Neither lot alone can exceed minimum demand. Check its expected payoff analytically.
    for i in range(2):
        for z, state in enumerate(STATES):
            margin = SIZE[i]*(6+139*YIELD[i][state[i]])-ASK[i]
            assert abs(values[z,i+1]-margin) < 1e-8
    save("inputs.csv", "lot size price_usd report_usd yield_low yield_high green_low green_high",
         (("AB"[i], SIZE[i], ASK[i], FEES[i], *YIELD[i], *GREEN[i]) for i in range(2)))
    save("states.csv", "high_a high_b probability neither_usd a_usd b_usd both_usd",
         ((*s, PRIOR[z], *values[z]) for z,s in enumerate(STATES)))
    optimum, policy, nodes = solve(values)
    assert abs(exhaustive(values)-optimum) < 1e-8
    policies = {label:fixed(values,reports) for label,reports in zip(LABELS, ORDERS)}
    policies["adaptive"] = policy
    rows = [(name,*evaluate(values,strategy)) for name,strategy in policies.items()]
    assert abs(optimum-rows[-1][1]) < 1e-8
    assert all(abs(sum(row[5:])-1) < 1e-8 for row in rows)
    save("summary.csv","reports net_usd gross_usd report_fees_usd expected_reports "
         "p_neither p_a p_b p_both",rows)
    save("posterior.csv","report_a report_b p_ll p_lh p_hl p_hh buy_if_stop stop_usd "
         "read_a_usd read_b_usd decision optimal_usd",
         ((*show(obs),*post,LABELS[buy],stop,options.get("A",""),options.get("B",""),
           policy[obs][0], best) for obs,(best,stop,buy,post,options) in sorted(nodes.items())))
    baseline = rows[0][1]
    free = solve(values, fees=(0,0))[0]
    informed = PRIOR @ values.max(axis=1)
    assert baseline <= optimum <= free + 1e-8 and free <= informed + 1e-8
    assert abs(solve(values,signal=((.5,.5),(.5,.5)))[0]-baseline) < 1e-8
    assert abs(solve(values,fees=(10000,10000))[0]-baseline) < 1e-8
    save("information.csv","no_reports_usd optimal_paid_usd free_reports_usd known_state_usd "
         "net_gain_usd sample_information_usd perfect_state_information_usd",
         [(baseline,optimum,free,informed,optimum-baseline,free-baseline,informed-baseline)])
    fees = []
    for price in range(111):
        val, rule, _ = solve(values,fees=(FEES[0],price))
        fees.append((price,rule[ROOT][0],val-baseline))
    assert np.all(np.diff([r[2] for r in fees]) <= 1e-8)
    save("fees.csv", "report_b_usd first_action net_gain_usd",fees)
    stress = []
    for name,p in [("base",PRIOR),("mostly_high",np.array([.04,.15,.06,.75])),
                   ("mostly_low",np.array([.75,.10,.10,.05]))]:
        best, new_policy, _ = solve(values, prior=p)
        frozen = evaluate(values,policy,prior=p)[0]
        quiet = (p @ values).max()
        assert best >= max(frozen,quiet)-1e-8
        stress.append((name,*p,frozen,quiet,best,new_policy[ROOT][0]))
    save("prior_shift.csv","case p_ll p_lh p_hl p_hh frozen_usd no_reports_usd "
         "reoptimized_usd first_action",stress)
    draw(rows,fees)
    print((OUT/"information.csv").read_text(encoding="utf-8"))
    print("Verified all 804 report and purchase trees.")


if __name__ == "__main__":
    main()
