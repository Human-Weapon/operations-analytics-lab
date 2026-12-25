"""Recompute decision quantities from stored evidence without importing generators."""
from collections import Counter
import csv
from fractions import Fraction
from math import comb
from pathlib import Path
from statistics import mean, stdev
import unittest

ROOT = Path(__file__).resolve().parents[1] / "projects"


def read(number, table):
    folder, = ROOT.glob(f"{number}-*")
    with (folder / "results" / (table + ".csv")).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class DecisionTests(unittest.TestCase):
    def test_published_receiving_gate(self):
        plan, = [p for p in read(37, "policies") if p["plan"] == "double"]
        self.assertEqual([int(plan[k]) for k in ("n1", "n2", "accept_early", "accept_final")],
                         [30, 45, 0, 2])
        gate, = read(37, "gate")
        s = Fraction(gate["minimum_sensitivity"])
        tick = Fraction(1, 10**8)
        self.assertEqual(s % tick, 0)

        def acceptance(d, sensitivity):
            # Pre-draw all 75 units. With more than two hits overall, the lot
            # passes only when every hit falls in the last 45 (early stop).
            total = 0
            for k in range(d + 1):
                sample = Fraction(comb(d, k)*comb(400-d, 75-k), comb(400, 75))
                for hits in range(k + 1):
                    prob = comb(k, hits)*sensitivity**hits*(1-sensitivity)**(k-hits)
                    accepted = 1 if hits <= 2 else Fraction(comb(45, hits), comb(75, hits))
                    total += sample*prob*accepted
            return total

        good, bad = acceptance(4, s), acceptance(32, s)
        self.assertGreaterEqual(good, Fraction(95, 100))
        self.assertLessEqual(bad, Fraction(1, 10))
        self.assertGreater(acceptance(32, s-tick), Fraction(1, 10))
        for expected, field in ((good, "good_pass"), (bad, "bad_pass")):
            self.assertEqual(round(expected, 12), Fraction(gate[field]))

    def test_print_shop_pays_customer_credit(self):
        # Expected costs in cents include $30 times each provider's late rate.
        for r in read(29, "evaluation"):
            exploration = {"base": 36, "sparse": 3}[r["log"]]
            saving = 0
            for p in read(29, "profiles"):
                b, f, d = (int(p[x]) for x in ("bulk", "finish", "distant"))
                costs = (950 + 1180*b + 780*f + 540*d,
                         1440 + 500*b + 730*f - 150*d,
                         1550 + 680*b - 100*f + 170*d)
                incumbent = costs[int(p["incumbent"])]
                baseline = incumbent + Fraction(exploration, 100)*(Fraction(sum(costs), 3)-incumbent)
                saving += Fraction(p["prior_probability"])*(baseline-costs[int(p["proposed"])])
            self.assertEqual(saving/100, Fraction(r["oracle"]))

    def test_press_surfaces_by_symmetry(self):
        # Orthogonal contrasts for the balanced corners, axes and extra center runs.
        observed = read(39, "design")
        grid = read(39, "grid")
        self.assertEqual(len(grid), 41**2)
        for field in ("strength", "ripple"):
            totals = [Fraction(0)] * 6
            for r in observed:
                x, y = int(r["heat"]), int(r["pressure"])
                for j, weight in enumerate((1, x, y, x*y, x*x, y*y)):
                    totals[j] += weight * Fraction(r[field])
            total, sx, sy, cross, xx, yy = totals
            a = (50*total - 30*(xx+yy)) / 700
            curvature = (50*(xx+yy) - 60*total) / 700
            contrast = (xx-yy) / 10
            for r in grid:
                x, y = Fraction(r["heat"]), Fraction(r["pressure"])
                predicted = a + (sx*x + sy*y)/30 + cross*x*y/20
                predicted += ((curvature+contrast)*x*x + (curvature-contrast)*y*y)/2
                self.assertEqual(round(predicted, 8), Fraction(r[field+"_fit"]))
                self.assertEqual(round(10000+1100*x+650*y+150*x*x), int(r["cents"]))

    def test_market_spillovers(self):
        series = read(26, "paths")
        weights = {int(r["market"]): float(r["weight"]) for r in read(26, "donors")}
        self.assertAlmostEqual(sum(weights.values()), 1, delta=.000002)
        markets = {(int(r["week"]), int(r["market"])): r for r in read(26, "markets")}
        self.assertEqual(len(markets), 21*120)
        decision = {r["method"]: float(r["net_usd"]) for r in read(26, "decision")}
        for week in range(1, 121):
            row = series[week-1]
            self.assertEqual(float(row["actual"]), float(markets[week, 0]["orders"]))
            for scenario, field in (("synthetic", "orders"), ("spill", "orders_with_spillover")):
                rebuilt = sum(w*int(markets[week, key][field]) for key, w in weights.items())
                # Displayed market weights are rounded to seven decimal places.
                self.assertAlmostEqual(rebuilt, float(row[scenario]), delta=.004)
        for name, dollars in decision.items():
            lift = sum(float(r["actual"])-float(r[name]) for r in series[104:])
            self.assertAlmostEqual(dollars, 36*lift-55000, delta=.001)
        self.assertTrue(decision["spill"] < 0 < decision["synthetic"])

    def test_promise_dates(self):
        orders = read(27, "promises")
        self.assertEqual(len({r["id"] for r in orders}), 5000)
        for r in read(27, "coverage"):
            family = r["family"]
            members = [o for o in orders if family in ("All", o["family"])]
            self.assertEqual(int(r["n"]), len(members))
            actual = "actual_h" if r["scenario"] == "mix" else "slower_h"
            promise = r["rule"] + "_h"
            gaps = [float(o[actual])-float(o[promise]) for o in members]
            self.assertAlmostEqual(100*mean(g <= 0 for g in gaps), float(r["on_time_pct"]), places=5)
            self.assertAlmostEqual(mean(max(0, g) for g in gaps), float(r["late_h_per_order"]), places=5)

    def test_open_quotes(self):
        history = read(28, "history")
        unseen = read(28, "open_at_seven")
        self.assertEqual(sum(o["final_state"] == "accepted" for o in unseen), 855)
        slot_expectation = 0.
        for group, size in Counter(o["class"] for o in unseen).items():
            past = [(int(r["last_day"]), r["state"]) for r in history if r["class"] == group]
            survival, won = 1., 0.
            for day in range(8, 31):
                risk = sum(t >= day for t, _ in past)
                wins = past.count((day, "accepted"))
                losses = past.count((day, "canceled"))
                won += survival*wins/risk
                survival *= 1-(wins+losses)/risk
            slot_expectation += size*won
        forecast, = [r for r in read(28, "capacity") if r["method"] == "competing"]
        self.assertAlmostEqual(slot_expectation, float(forecast["expected"]), places=5)
        draws = [int(r["accepted"]) for r in read(28, "draws")]
        self.assertEqual(len(draws), 4000)
        self.assertEqual(sorted(draws)[3799], 919)
        for row in read(28, "reserves"):
            self.assertAlmostEqual(mean(v > int(row["slots"]) for v in draws),
                                   float(row["shortfall_probability"]))

    def test_cost_of_switching(self):
        for row in read(29, "evaluation"):
            log = read(29, row["log"] + "_log")
            effects, weights = [], []
            for job in log:
                cost = int(job["cost_cents"])/100
                prob = float(job["p"+job["proposed"]])
                self.assertGreater(prob, 0)
                weight = float(job["provider"] == job["proposed"])/prob
                effects.append((1-weight)*(cost-float(job["direct_usd"])))
                weights.append(weight)
            self.assertEqual(len(effects), 9000)
            self.assertAlmostEqual(sum(weights)**2/sum(w*w for w in weights), float(row["effective_n"]), places=5)
            net = sum(effects)-4800
            self.assertAlmostEqual(net, float(row["net_usd"]), delta=.005)
            self.assertAlmostEqual(net-1.96*stdev(effects)*len(effects)**.5, float(row["low_net_usd"]), delta=.01)

    def test_overflow_backward_equations(self):
        # From every possible backlog and previous arrival, propagate the risk backwards.
        for row in read(30, "capacity"):
            rho = float(row["rho"])
            for field, slots in [("ppm", int(row["slots"])), ("previous_ppm", int(row["slots"])-1)]:
                risk = [[0., 0.] for _ in range(slots+1)]
                for _ in range(60):
                    prev = risk + [[1., 1.]]
                    risk = [[(1-p)*prev[max(0, q-1)][0]+p*prev[q+1][1]
                             for p in ((1-rho)*.29, (1-rho)*.29+rho)] for q in range(slots+1)]
                estimate = 1e6*(.71*risk[0][0]+.29*risk[0][1])
                self.assertAlmostEqual(estimate, float(row[field]), places=5)
                self.assertEqual(estimate < 10, field == "ppm")
