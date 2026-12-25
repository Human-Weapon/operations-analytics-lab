"""Exact two-order cutting and remnant allocation with a finite storage rack."""
import csv
from functools import lru_cache
from itertools import combinations, product
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


OUT = Path(__file__).resolve().parent / "results"
BAR, KERF = 6100, 3
WIDTHS = (2497, 2097, 1597, 997)
FIRST = (2, 3, 2, 2)
ZERO = (0,) * len(WIDTHS)
PRICE, HANDLE, BAY = 96, 3, 5
# Second-order scenarios and their exact model probabilities in percent.
ORDERS = ((4, 0, 1, 0), (0, 4, 0, 1), (1, 1, 1, 1),
          (0, 0, 4, 2), (2, 1, 0, 1), (0, 1, 1, 5))
WEIGHTS = (29, 22, 16, 13, 12, 8)
SHIFT = (5, 7, 8, 30, 10, 40)


def save(name, fields, rows):
    with (OUT/name).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields.split())
        w.writerows(rows)


def used(pattern):
    return sum((size+KERF)*n for size,n in zip(WIDTHS, pattern))


def minus(required, cut):
    return tuple(a-b for a,b in zip(required, cut))


@lru_cache(None)
def patterns(required, size):
    return tuple(p for p in product(*(range(q+1) for q in required)) if used(p) <= size)


def partitions(left, previous=ZERO):
    if left == ZERO:
        yield ()
        return
    for cut in patterns(left, BAR):
        if cut != ZERO and cut >= previous:
            for suffix in partitions(minus(left, cut), cut):
                yield (cut,) + suffix


def first_stage():
    # A shorter first plan with the same saved lengths dominates a longer one.
    # Equal-length remnants are interchangeable for the second order.
    plans = {}
    for cuts in partitions(FIRST):
        candidates = [BAR-used(p) for p in cuts if BAR-used(p) >= min(WIDTHS)+KERF]
        for n in range(min(3, len(candidates))+1):
            for keep in combinations(candidates, n):
                rack = tuple(sorted(keep, reverse=True))
                if rack not in plans or len(cuts) < len(plans[rack]):
                    plans[rack] = cuts
    return plans


@lru_cache(None)
def recourse(left, rack):
    # Exhaust rack positions first (including a skip), then open identical fresh bars.
    if not rack and left == ZERO:
        return 0, ()
    size = rack[0] if rack else BAR
    candidates = []
    for cut in patterns(left, size):
        if not rack and not cut[next(i for i, q in enumerate(left) if q)]:
            continue  # Fresh bars may be relabeled so the next one cuts the first open item.
        n, rest = recourse(minus(left, cut), rack[1:])
        candidates.append((n + int(not rack), (cut,)+rest))
    return min(candidates)


def bin_oracle(required, rack):
    # Independent item-by-item feasibility test with identical-capacity symmetry breaking.
    items = [length+KERF for length, n in zip(WIDTHS, required) for _ in range(n)]
    def pack(i, free):
        if i == len(items):
            return True
        for capacity in sorted(set(free)):
            if capacity >= items[i]:
                remaining = list(free)
                remaining.remove(capacity)
                remaining.append(capacity - items[i])
                if pack(i+1, remaining):
                    return True
        return False
    for n in range(len(items)+1):
        if sum(items) <= n*BAR + sum(rack) and pack(0, rack + (BAR,)*n):
            return n
    raise RuntimeError("Packing failed")


def bill(cuts, rack, new):
    return (len(cuts) + new)*PRICE + (HANDLE+BAY)*len(rack)


def optimize(plans, orders, weights, capacity=3, unit_cost=HANDLE+BAY):
    assert sum(weights) == 100
    def objective(rack):
        expected_bars = sum(w*recourse(o, rack)[0] for o, w in zip(orders, weights))
        cents = PRICE*(100*len(plans[rack])+expected_bars) + 100*unit_cost*len(rack)
        return cents, len(rack), len(plans[rack]), rack
    return min((r for r in plans if len(r)<=capacity), key=objective)


def best_fit():
    # Tightest open length that fits, descending order of piece size.
    free, cuts = [], []
    for i, n in enumerate(FIRST):
        for _ in range(n):
            width = WIDTHS[i]+KERF
            options = [(room, j) for j,room in enumerate(free) if room >= width]
            if options:
                _, j = min(options)
            else:
                j = len(free)
                free.append(BAR)
                cuts.append(list(ZERO))
            free[j] -= width
            cuts[j][i] += 1
    leftovers = [x for x in free if x >= min(WIDTHS)+KERF]
    return tuple(tuple(row) for row in cuts), tuple(sorted(leftovers, reverse=True)[:3])


def audit_plan(first, rack, order):
    new, next_cuts = recourse(order, rack)
    assert len(rack) <= 3 and len(next_cuts) == len(rack)+new
    assert tuple(map(sum, zip(*first))) == FIRST
    assert tuple(map(sum, zip(*next_cuts))) == order
    offcuts = [BAR-used(pattern) for pattern in first]
    assert min(offcuts) >= 0
    for length in rack:
        offcuts.remove(length)  # Each saved piece consumes one distinct physical remnant.
    final_trim = [size-used(cut) for size, cut in zip(rack + (BAR,)*new, next_cuts)]
    assert min(final_trim) >= 0
    trim = sum(offcuts)+sum(final_trim)
    gross = BAR*(len(first)+new)
    kerf = KERF*(sum(FIRST)+sum(order))
    parts = sum((a+b)*w for a,b,w in zip(FIRST, order, WIDTHS))
    assert gross == parts+kerf+trim
    return new, trim, kerf, parts


def ledger(first, rack):
    ids, remaining, records = {}, list(rack), []
    for i, cut in enumerate(first):
        leftover = BAR-used(cut)
        stored = leftover in remaining
        if stored:
            remaining.remove(leftover)
            ids.setdefault(leftover, []).append(i)
        records.append((1, "known", i, BAR, *cut, leftover, int(stored)))
    assert not remaining
    for i, order in enumerate(ORDERS):
        available = {key: values.copy() for key, values in ids.items()}
        new, cuts = recourse(order, rack)
        for j, (size, cut) in enumerate(zip(rack + (BAR,)*new, cuts)):
            origin = available[size].pop() if j < len(rack) else len(first)+j-len(rack)
            records.append((2, chr(65+i), origin, size, *cut, size-used(cut), 0))
    save("cuts.csv", "stage case bar_id input_mm n2497 n2097 n1597 n997 remainder_mm keep", records)


def draw(first, rack, costs):
    ink, blue, teal, rust, gray = "#152D42", "#366F9F", "#04786C", "#B64832", "#536679"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink})
    fig = plt.figure(figsize=(13, 6.1), facecolor="white")
    fig.text(.05,.915,"FABRICATION    /    TWO SYNTHETIC ORDERS",color=teal,weight="bold")
    fig.text(.05,.826,"When opening a fourth bar today saves money",size=21,weight="bold")
    fig.text(.05,.746,"Keep two offcuts for the second order. The extra bar pays off in "
             "two of six demand scenarios.",size=12,color=gray)
    fig.text(.05,.625,"First order on four 6,100 mm bars",weight="bold",size=13)
    left = fig.add_axes([.05,.23,.46,.345])
    left.axis("off")
    left.set(xlim=(0,BAR),ylim=(3.5,-.5))
    saved = list(rack)
    for i, cut in enumerate(first):
        at = 0
        for qty, width in zip(cut, WIDTHS):
            for _ in range(qty):
                left.barh(i,width+KERF,left=at,color=blue,edgecolor="white",height=.67)
                left.text(at+width/2, i, f"{width:,}", va="center", ha="center",
                          color="white",weight="bold",size=10)
                at += width+KERF
        length = BAR-at
        keep = length in saved
        left.barh(i,length,left=at,color=teal if keep else "#CBD7DE",edgecolor="white",height=.67)
        if keep:
            saved.remove(length)
            left.text(at+length/2, i, f"Keep {length:,}", va="center", ha="center",
                      color="white",weight="bold",size=10)
    for x, c, text in [(.05,blue,"Cut part"),(.19,teal,"Store for later"),(.38,gray,"Scrap")]:
        fig.text(x,.158,"■  "+text,weight="bold",color=c,size=10)
    fig.text(.575,.625,"Savings vs. three bars and no storage", weight="bold",size=12)
    right = fig.add_axes([.575,.223,.38,.355])
    right.axis("off")
    right.set(xlim=(-72,107),ylim=(5.5,-.5))
    right.axvline(0,color=gray,lw=1)
    for i, diff in enumerate(costs):
        color = teal if diff>0 else rust
        right.text(-72,i,f"{chr(65+i)}    {WEIGHTS[i]:2d}%",va="center",color=ink)
        right.barh(i,diff,color=color,height=.52)
        right.text(diff+(3 if diff>0 else -3), i, ("+$" if diff>0 else "−$")+str(abs(diff)),
                   va="center",ha="left" if diff>0 else "right",color=color,weight="bold")
    fig.text(.575,.158,"Letters identify orders. Percentages show probabilities.",color=gray,size=10)
    fig.text(.05,.053,"Lengths in mm. Each piece consumes 3 mm of saw loss. "
             "Savings include $8 per stored offcut and $96 per new bar.",color=gray,size=10,parse_math=False)
    fig.savefig(OUT/"decision.png",dpi=140,metadata={"Software":"Matplotlib"})
    plt.close(fig)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    OUT.mkdir(exist_ok=True)
    plans = first_stage()
    assert len(plans[()]) == bin_oracle(FIRST, ())
    assert used((1, 0, 0, 0)) == 2500
    assert recourse((1,0,0,0), (2499,))[0] == 1
    assert recourse((1,0,0,0), (2500,))[0] == 0
    for rack in plans:
        for o in ORDERS:
            assert recourse(o, rack)[0] == bin_oracle(o, rack)
    mean = tuple(round(x) for x in np.average(ORDERS, axis=0, weights=WEIGHTS))
    save("orders.csv", "case n2497 n2097 n1597 n997 probability_pct shift_pct",
         [("known", *FIRST, "", ""), ("rounded_mean", *mean, "", ""),
          *((chr(65+i), *o, WEIGHTS[i], SHIFT[i]) for i,o in enumerate(ORDERS))])
    selected = optimize(plans, ORDERS, WEIGHTS)
    policies = {"no_rack": (plans[()], ()), "best_fit": best_fit()}
    for name, r in [("mean", optimize(plans, [mean], [100])), ("stochastic", selected),
                    ("shift_optimum", optimize(plans, ORDERS, SHIFT))]:
        policies[name] = plans[r], r
    results, by_order, outcomes = [], [], {}
    for name, (first, rack) in policies.items():
        bills, trims = [], []
        for i, order in enumerate(ORDERS):
            new, trim, loss, parts = audit_plan(first, rack, order)
            bills.append(bill(first, rack, new))
            trims.append(trim)
            by_order.append((name, chr(65+i), len(first), len(rack), new, parts, loss, trim, bills[-1]))
        outcomes[name] = np.array(bills)
        results.append((name, len(first), " ".join(map(str,rack)), len(rack),
                        np.dot(WEIGHTS,bills)/100, np.dot(SHIFT,bills)/100, np.dot(WEIGHTS,trims)/100))
    save("summary.csv", "policy bars_today stored_lengths_mm rack_slots base_usd shifted_usd mean_trim_mm",
         results)
    save("outcomes.csv", "policy case bars_today slots bars_later parts_mm kerf_mm scrap_mm cost_usd",
         by_order)
    sensitivity = []
    for fee in range(31):
        for capacity in range(4):
            r = optimize(plans, ORDERS, WEIGHTS, capacity, fee)
            bars = [len(plans[r])+recourse(o,r)[0] for o in ORDERS]
            cost = PRICE*np.dot(WEIGHTS,bars)/100 + fee*len(r)
            sensitivity.append((capacity, fee, len(plans[r]), len(r), cost))
    save("sensitivity.csv", "capacity fee_per_offcut_usd bars_today slots expected_usd", sensitivity)
    ledger(plans[selected], selected)
    draw(plans[selected], selected, outcomes["no_rack"]-outcomes["stochastic"])
    print(len(plans), "distinct inventories checked")
    print((OUT/"summary.csv").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
