"""Incrementally maintain a grouped join with deletes and exact distinct counts."""
from collections import Counter, defaultdict
from contextlib import closing
from random import Random
import sqlite3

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

BATCHES = ("local","popular","local","medium","remove","restore","bulk","idle","boundary")*6
FACTS, SKUS = 6000, 80


def line(rng):
    return (rng.randrange(10),0 if rng.random()<.58 else rng.randrange(1,SKUS),rng.randint(1,20))


def product(rng):
    return rng.randrange(6),rng.randint(120,8900)


def changes(rng, kind, facts, catalog):
    count = {"local":18,"popular":12,"medium":1100,"bulk":4100,
             "remove":10,"restore":10,"idle":0,"boundary":1650}[kind]
    edits = {i:line(rng) for i in rng.sample(sorted(facts),count)}
    products = {}
    if kind == "idle":
        return edits,products
    # Include a quantity edit on a key whose category or availability also changes.
    k = {"popular":0,"remove":1,"restore":1}.get(kind,2)
    if kind in ("local","bulk","medium"):
        victim = next(i for i in edits if i>2)
        edits[victim] = None
        edits[max(facts)+1] = line(rng)
    for i in range(3):
        edits.pop(i,None)
    site,sku,qty = facts[k]
    edits[k] = (site,sku,qty+1)
    products[k] = None if kind=="remove" else product(rng)
    if kind in ("bulk","boundary"):
        products.update({s:product(rng) for s in range(3,SKUS,2)})
    return edits,products


def signed(current, edits):
    result = []
    for i, new in edits.items():
        if i in current:
            result.append((-1,i,current[i]))
        if new is not None:
            result.append((1,i,new))
    return result


def contributions(facts, catalog, index, left, right):
    """Expand ΔF×D + F×ΔD + ΔF×ΔD against the old state."""
    detail = defaultdict(lambda:[0,0,0])
    corrected = defaultdict(int)
    by_key = defaultdict(list)
    visits = [0,0,0]

    def emit(sign, row, dim, term):
        site,sku,qty = row
        cat,price = dim
        cell = detail[site,cat,sku]
        cell[0] += sign
        cell[1] += sign*qty
        cell[2] += sign*qty*price
        if term==2:
            corrected[site,cat] += sign*qty*price

    for sign,_,row in left:
        visits[0] += 1
        by_key[row[1]].append((sign,row))
        if row[1] in catalog:
            emit(sign,row,catalog[row[1]],0)
    for sign,sku,dim in right:
        for i in index[sku]:
            visits[1] += 1
            emit(sign,facts[i],dim,1)
        for other,row in by_key[sku]:
            visits[2] += 1
            emit(sign*other,row,dim,2)
    return detail,visits,sum(n!=0 for n in corrected.values())


def apply_delta(occupancy, report, detail):
    """Update each distinct count once, after combining every change in its cell."""
    for key,(n,quantity,cents) in detail.items():
        old = occupancy.get(key,0)
        new = old+n
        assert new >= 0
        if new:
            occupancy[key] = new
        else:
            occupancy.pop(key,None)
        group = key[:2]
        current = report.get(group,(0,0,0,0))
        moves = n, int(new>0)-int(old>0), quantity, cents
        updated = tuple(a+b for a,b in zip(current,moves))
        if updated[0]:
            report[group] = updated
        else:
            assert updated==(0,0,0,0)
            report.pop(group,None)


def commit(current,edits,index=None):
    for i,new in edits.items():
        if i in current:
            old = current.pop(i)
            if index is not None:
                index[old[1]].remove(i)
        if new is not None:
            current[i] = new
            if index is not None:
                index[new[1]].add(i)


def verify(db,facts,catalog,occupancy,report):
    # Independent rebuild from both complete base relations.
    db.executescript("DELETE FROM lines; DELETE FROM products;")
    db.executemany("INSERT INTO lines VALUES (?,?,?)",facts.values())
    db.executemany("INSERT INTO products VALUES (?,?,?)",[(k,*v) for k,v in catalog.items()])
    exact = db.execute("""SELECT site,category,COUNT(*),COUNT(DISTINCT sku),
             SUM(qty),SUM(qty*price) FROM lines JOIN products USING(sku) GROUP BY site,category""")
    assert {r[:2]:r[2:] for r in exact}==report
    support = db.execute("""SELECT site,category,sku,COUNT(*) FROM lines
                           JOIN products USING(sku) GROUP BY site,category,sku""")
    assert {r[:3]:r[3] for r in support}==occupancy


def replay(db):
    db.executescript("""CREATE TABLE lines(site,sku,qty);
                        CREATE TABLE products(sku PRIMARY KEY,category,price);""")
    rng = Random(35001)
    facts = {i:line(rng) for i in range(FACTS)}
    facts.update({i:(i,i,1) for i in range(3)})
    catalog = {k:product(rng) for k in range(SKUS)}
    index = defaultdict(set)
    for i,row in facts.items():
        index[row[1]].add(i)
    occupancy, report = {}, {}
    initial,_,_ = contributions({},catalog,{},signed({},facts),[])
    apply_delta(occupancy,report,initial)
    verify(db,facts,catalog,occupancy,report)
    rows, totals = [], []
    for batch,kind in enumerate(BATCHES,1):
        edits, products = changes(rng,kind,facts,catalog)
        left, right = signed(facts,edits), signed(catalog,products)
        # Selectors see change counts and index sizes before propagation.
        estimate = len(left) + sum(len(index[sku]) for _,sku,_ in right)
        incoming = Counter(row[1] for _,_,row in left)
        adjusted = estimate + sum(incoming[sku] for _,sku,_ in right)
        naive = len(edits)+len(products) <= .10*(len(facts)+len(catalog))
        detail,visits,wrong = contributions(facts,catalog,index,left,right)
        assert sum(visits[:2])==estimate and sum(visits)==adjusted
        before = dict(report)
        apply_delta(occupancy,report,detail)
        commit(facts,edits,index)
        commit(catalog,products)
        verify(db,facts,catalog,occupancy,report)
        assert sum(map(len,index.values())) == len(facts)
        changed = sum(before.get(k)!=report.get(k) for k in before.keys()|report.keys())
        rows.append((batch,kind,len(edits),len(products),*visits,estimate,sum(visits),
                     len(facts),int(naive),changed,adjusted,wrong))
        totals.extend((batch,*key,*values) for key,values in sorted(report.items()))
    assert all((r[-1]>0)==(r[1]!="idle") for r in rows)
    return rows,totals


def compare(rows):
    trials,summary = [],[]
    for cost in (1,2,4):
        for rule in ("full","delta","ten_percent","fanout","interaction","hindsight"):
            work,updates = 0,0
            for row in rows:
                batch,kind,_,_,_,_,_,estimate,visits,full,naive,_,adjusted,_ = row
                use_delta = {"full":False, "delta":True, "ten_percent":bool(naive),
                             "fanout":cost*estimate<=full, "interaction":cost*adjusted<=full,
                             "hindsight":cost*visits<=full}[rule]
                if kind == "idle":
                    trials.append((cost,rule,batch,kind,"skip",0))
                    continue
                actual = cost*visits if use_delta else full
                work += actual
                updates += use_delta
                trials.append((cost,rule,batch,kind,"delta" if use_delta else "full",actual))
            baseline = sum(r[9] for r in rows if r[1]!="idle")
            active = sum(r[1]!="idle" for r in rows)
            summary.append((cost,rule,updates,active-updates,work,round(100*(1-work/baseline),2)))
        assert min(r[4] for r in summary if r[0]==cost)==summary[-1][4]==summary[-2][4]
    return trials,summary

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


def draw(rows,summary):
    fig = figure("35    /    MATERIALIZED VIEWS", "A single product edit can require more visits than a full scan",
                 "The selector estimates how many order lines each changed catalog key reaches before it chooses a refresh.")
    ax = fig.add_axes([.132,.230,.315,.402])
    ax.set_title("Mean visits for signed changes")
    kinds = ["local","medium","popular","boundary","bulk"]
    values = [np.mean([r[8] for r in rows if r[1]==k]) for k in kinds]
    ax.barh(range(5),values,color=[TEAL,TEAL,RUST,RUST,RUST],height=.55)
    ax.set_yticks(range(5),["Local edits","Medium batch","Popular item","Near cutoff","Bulk edits"])
    for i,n in enumerate(values):
        ax.text(n+170,i,f"{n:,.0f}",weight="bold",va="center",size=10)
    ax.axvline(FACTS,color=MUTED,ls="--",lw=1.5)
    ax.set_xticks(range(0,18000,3000), ["0","3k","6k","9k","12k","15k"])
    ax.set(ylim=(4.5,-.5),xlim=(0,max(values)*1.24),xlabel="Order-line visits per batch")
    ax.grid(axis="x")
    bx = fig.add_axes([.574,.230,.361,.402])
    bx.set_title("Total work as update cost changes")
    for rule,label,color in [("delta","All deltas",RUST),("ten_percent","10% rule",BLUE),
                             ("full","Full rebuild",MUTED),("interaction","Count overlaps",TEAL)]:
        values = [r[4]/1000 for r in summary if r[1]==rule]
        bx.plot([1,2,4],values,color=color,lw=2.2,marker="o",label=label)
    bx.grid(axis="y")
    bx.set_xticks([1,2,4],["1×","2×","4×"])
    bx.set(xlabel="Relative cost of a delta visit",ylabel="Thousands of work units",ylim=(0,None))
    bx.legend(loc="upper left",ncol=2,frameon=False,fontsize=9)
    save(fig, "The dashed line marks 6,000 visits for a full scan. A work unit represents one sequential line visit. Timings are outside this model.")


def main():
    with closing(sqlite3.connect(":memory:")) as db:
        rows,totals = replay(db)
    trials,summary = compare(rows)
    write("batches.csv","batch kind line_edits catalog_edits line_visits catalog_visits "
          "interaction_visits estimated_visits delta_visits full_visits ten_percent_delta "
          "groups_changed adjusted_estimate wrong_value_groups_without_interaction",rows)
    write("report.csv","batch site category lines distinct_products units value_cents",totals)
    write("refresh.csv","delta_weight rule batch kind method work",trials)
    write("policies.csv","delta_weight rule incremental_batches full_batches work saved_pct",summary)
    draw(rows,summary)
    print((OUT / "policies.csv").read_text(encoding="utf-8"))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable verification")
    OUT.mkdir(exist_ok=True)
    main()
