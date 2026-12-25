"""Two rail contracts, common barge capacity and continuous routing recourse."""
import csv
from itertools import combinations, product
from pathlib import Path
import numpy as np
from scipy.optimize import linprog, milp, Bounds, LinearConstraint
from scipy.sparse import block_diag, hstack, vstack, csr_matrix
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


OUT = Path(__file__).resolve().parent / "results"
# Quantities in thousand short tons, objective in thousand USD.
# Rows are origins. Columns are barge, rail A, rail B and emergency road.
COST = np.array([[14., 27., 39., 69.], [17., 41., 25., 63.]])
FEE = np.array([7.4, 6.6])
DESIGNS = np.array(sorted(((a, b) for a, b in product(range(7), repeat=2) if a+b <= 8),
                          key=lambda x: (sum(x), x)))
TRAIN, TEST = 40, 360
DEMAND = np.repeat(np.eye(2), 4, axis=1)
CAPACITY = np.tile(np.eye(4)[:3], 2)


def save(name, fields, rows):
    with (OUT/name).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields.split())
        for row in rows:
            w.writerow([round(float(x), 6) if isinstance(x, (float, np.floating)) else x for x in row])


def weeks(seed, count, drought):
    rng = np.random.default_rng(seed)
    low = rng.random(count) < drought
    harvest = rng.normal(size=count)
    a = np.clip(7 + .85*harvest + rng.normal(0, .55, count), 4.5, 10)
    b = np.clip(5 + .62*harvest + rng.normal(0, .78, count), 2, 8)
    river = np.where(low, 4.3, 11.8) + rng.normal(0, .95, count)
    return np.round(np.column_stack((a, b, np.clip(river, 1, 14))), 2), low


def dual_extremes():
    # Dual potentials u for shipment balances and nonpositive v for the three capacities.
    a = np.vstack([np.column_stack((DEMAND.T, CAPACITY.T)), np.eye(5)[2:]])
    c = np.r_[COST.ravel(), np.zeros(3)]
    vertices = set()
    for subset in combinations(range(len(c)), 5):
        idx = list(subset)
        m = a[idx]
        if abs(np.linalg.det(m)) < 1e-9:
            continue
        v = np.linalg.solve(m, c[idx])
        if np.all(a @ v <= c + 1e-8):
            assert np.allclose(v, np.rint(v))
            vertices.add(tuple(np.rint(v).astype(int)))
    values = np.array(sorted(vertices))
    assert np.all(a @ values.T <= c[:, None])
    return values


def decompose(states, vertices):
    # Multi-cut Benders master solved exactly on the small reservation lattice.
    lb = np.zeros((len(DESIGNS), len(states)))
    upfront = DESIGNS @ FEE
    best, incumbent, trace = np.inf, None, []
    for i in range(1, len(DESIGNS)+2):
        master = upfront + lb.mean(axis=1)
        j = int(np.argmin(master.round(8)))
        lower = master[j]
        dual_values = states @ vertices[:, :3].T + DESIGNS[j] @ vertices[:, 3:].T
        slopes = vertices[np.argmax(dual_values.round(8), axis=1)]
        cuts = np.sum(slopes[:, :3] * states, axis=1) + DESIGNS @ slopes[:, 3:].T
        assert np.allclose(cuts[j], dual_values.max(axis=1))
        evaluated = upfront[j] + cuts[j].mean()
        if evaluated < best - 1e-8:
            best, incumbent = evaluated, j
        trace.append((i, *DESIGNS[j], lower, evaluated, best, max(0, best - lower)))
        assert lower <= best + 1e-7
        if best - lower < 1e-7:
            assert np.all(np.diff([r[3] for r in trace]) >= -1e-7)
            return incumbent, best, trace
        lb = np.maximum(lb, cuts)
    raise RuntimeError("Benders failed to close the gap")


def extensive(states):
    # Independent primal mixed-integer model, with one shared pair of contracts.
    n = len(states)
    block = np.vstack([DEMAND, CAPACITY])
    shared = np.zeros((5, 2))
    shared[-2:] = -np.eye(2)
    matrix = hstack([np.tile(shared, (n, 1)), block_diag([block]*n)], format="csr")
    matrix = vstack([matrix, csr_matrix(np.r_[1, 1, np.zeros(8*n)])])
    hi = np.r_[np.column_stack((states, np.zeros((n, 2)))).ravel(), 8]
    lo = np.r_[np.column_stack((states[:, :2], np.full((n, 3), -np.inf))).ravel(), -np.inf]
    res = milp(np.r_[FEE, np.tile(COST.ravel()/n, n)], integrality=np.r_[1, 1, np.zeros(8*n)],
               bounds=Bounds(0, np.r_[6, 6, np.full(8*n, np.inf)]),
               constraints=LinearConstraint(matrix, lo, hi), options={"mip_rel_gap": 0.0})
    assert res.success and res.mip_gap < 1e-8
    return res.fun


def all_costs(states, vertices):
    # For external evaluation, take the largest feasible dual valuation at each design.
    scenarios = states @ vertices[:, :3].T
    return np.array([(scenarios + x @ vertices[:, 3:].T).max(axis=1) + x @ FEE for x in DESIGNS])


def verify_routes(states, contracts, expected):
    rows = []
    for i, (state, total) in enumerate(zip(states, expected, strict=True)):
        capacity = np.r_[state[2], contracts]
        lp = linprog(COST.ravel(), A_ub=CAPACITY, b_ub=capacity, A_eq=DEMAND,
                     b_eq=state[:2], method="highs")
        assert lp.success and abs(lp.fun + contracts @ FEE - total) < 1e-7
        shipments = lp.x.reshape(2, 4)
        assert np.all(shipments >= -1e-8)
        np.testing.assert_allclose(shipments.sum(axis=1), state[:2], atol=1e-8)
        assert np.all(shipments.sum(axis=0)[:3] <= capacity + 1e-8)
        rows.append((i, *state, *shipments.ravel(), total))
    save("routing.csv", "week supply_a supply_b river_capacity a_river a_train_a a_train_b "
         "a_road b_river b_train_a b_train_b b_road total_kusd", rows)


def draw(rows):
    ink, teal, rust, gray, grid = "#152D42", "#04786C", "#B64832", "#536679", "#DFE6E9"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.spines.left": False, "axes.spines.bottom": False,
                         "xtick.color": gray, "ytick.color": ink, "axes.labelcolor": gray,
                         "xtick.major.size": 0, "ytick.major.size": 0})
    test = {row[1]: np.array(row[6:8]) for row in rows if row[0] == "test"}
    normal, low = test["full"] - test["stochastic"]
    critical = normal / (normal - low)
    probabilities = np.linspace(0, 1, 101)
    differences = normal*(1-probabilities) + low*probabilities
    save("threshold.csv", "low_water_probability extra_block_cost_kusd breakeven_probability",
         ((p, diff, critical) for p, diff in zip(probabilities, differences)))
    fig = plt.figure(figsize=(13, 6.2), facecolor="white")
    fig.text(.05, .92, "GRAIN LOGISTICS    /    SYNTHETIC RESERVATION STUDY", color=teal, weight="bold")
    fig.text(.05, .83, "When does the eighth rail block pay for itself?", size=21, weight="bold")
    fig.text(.05, .756, "Weekly costs include the reservation fee, even when the shipper leaves "
             "capacity unused.", color=gray, size=12)
    left = fig.add_axes([.16,.245,.325,.395])
    left.set_title("Weekly cost by river condition", loc="left", pad=15, color=ink, weight="bold", size=12)
    left.set_axisbelow(True)
    left.grid(axis="x", color=grid)
    for y, key in enumerate(("spot","mean","stochastic","full")):
        a, b = test[key]
        left.plot([a,b], [y,y], color="#B8C7CD", lw=2)
        for val, sign, c in [(a,-1,teal), (b,1,rust)]:
            left.plot(val, y, "o", color=c, ms=7)
            left.text(val+sign*13, y, f"{val:.0f}", color=c, weight="bold",
                      ha="right" if sign < 0 else "left", va="center")
    left.set(xlim=(139,613), ylim=(3.6,-.45), xlabel="Thousands of USD")
    left.set_yticks(range(4), ["No blocks", "Mean input  0+2", "Scenarios  3+4", "Full  4+4"])
    left.set_xticks([200,300,400,500,600])
    fig.text(.17,.115,"●  Normal water",color=teal,weight="bold",size=10)
    fig.text(.325,.115,"●  Low water",color=rust,weight="bold",size=10)
    right = fig.add_axes([.595,.245,.35,.395])
    right.set_title("Extra cost of eight blocks vs. seven", loc="left", pad=15, color=ink,
                    weight="bold", size=12)
    right.axhline(0, color=gray, lw=1)
    right.axvline(critical, color=gray, ls="--", lw=1)
    right.plot([0,critical], [normal,0], color=rust, lw=3)
    right.plot([critical,1], [0,low], color=teal, lw=3)
    right.text(critical+.035, 4.8, f"Break-even at {critical:.1%}", weight="bold")
    right.text(.06,-8.5,"Eight costs less", color=teal,weight="bold")
    right.set(xlim=(0,1), ylim=(-12,9), xlabel="Assumed share of low-water weeks")
    right.set_xticks(np.arange(5)/4, ["0%", "25%", "50%", "75%", "100%"])
    right.set_yticks([-10,-5,0,5], ["−$10k","−$5k","$0","+$5k"])
    fig.text(.05,.043, "The threshold reweights the 360 test weeks while holding costs within "
             "each river condition fixed. One block covers 1,000 short tons.", color=gray,size=10)
    fig.savefig(OUT/"decision.png", dpi=140,metadata={"Software":"Matplotlib"})
    plt.close(fig)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    OUT.mkdir(exist_ok=True)
    samples = {"design": weeks(22001, TRAIN, .25), "test": weeks(22002, TEST, .25),
               "stress": weeks(22003, TEST, .55)}
    save("weeks.csv", "split week low_water supply_a supply_b river_capacity",
         ((name, i, int(dry[i]), *state) for name, (states, dry) in samples.items()
          for i, state in enumerate(states)))
    vertices = dual_extremes()
    train = samples["design"][0]
    chosen, optimum, trace = decompose(train, vertices)
    average, _, _ = decompose(train.mean(axis=0, keepdims=True), vertices)
    assert abs(extensive(train) - optimum) < 1e-7
    save("benders.csv", "iteration train_a train_b lower_kusd trial_kusd upper_kusd gap_kusd", trace)
    designs = {"spot": 0, "mean": average, "stochastic": chosen,
               "full": int(np.flatnonzero((DESIGNS == [4, 4]).all(axis=1))[0])}
    rows, design_rows, comparisons = [], [], []
    rng = np.random.default_rng(22004)
    for label, (states, dry) in samples.items():
        costs = all_costs(states, vertices)
        if label == "design":
            assert abs(costs.mean(axis=1).min() - optimum) < 1e-7
        if label == "test":
            verify_routes(states, DESIGNS[chosen], costs[chosen])
        for x, values in zip(DESIGNS, costs):
            design_rows.append((label, *x, values.mean(), np.quantile(values, .95)))
        indexes = rng.integers(len(states), size=(4000, len(states)))
        for rule, j in designs.items():
            cost = costs[j]
            rows.append((label, rule, *DESIGNS[j], DESIGNS[j] @ FEE, cost.mean(),
                         cost[~dry].mean(), cost[dry].mean(), np.quantile(cost, .95)))
            diff = cost - costs[chosen]
            interval = np.quantile(diff[indexes].mean(axis=1), [.025, .975])
            comparisons.append((label, rule, diff.mean(), *interval, (diff < -1e-7).sum()))
        oracle = costs.min(axis=0)
        assert np.all(oracle <= costs[chosen]+1e-8)
        rows.append((label, "foresight", "", "", "", oracle.mean(), oracle[~dry].mean(),
                     oracle[dry].mean(), np.quantile(oracle, .95)))
    save("summary.csv", "split policy train_a train_b reservation_kusd mean_kusd normal_kusd "
         "low_water_kusd p95_kusd", rows)
    save("alternatives.csv", "split train_a train_b mean_kusd p95_kusd", design_rows)
    save("comparisons.csv", "split reference stochastic_savings_kusd low_95 high_95 weeks_costlier", comparisons)
    draw(rows)
    print((OUT/"summary.csv").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
