"""Study filter drift using real Parquet row groups and a deterministic scan model."""
from tempfile import TemporaryDirectory

import duckdb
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


N = 131072
PHASES = ("training", "stable", "mixed", "shifted", "rebound")
ORDERS = {"arrival": "seq", "day": "d,sku,seq", "item": "sku,d,seq",
          "bands": "d // 16,sku,d,seq"}
LAYOUTS = {f"{k}_{n}": (sql, n) for k, sql in ORDERS.items() for n in (2048, 8192)}
PILOT = 12


def workload():
    rng = np.random.default_rng(31002)
    for phase in PHASES:
        for block in range(4):
            kinds = ["day"] * 9 + ["item"] * 2 + ["both"]
            for i, kind in enumerate(rng.permutation(kinds)):
                if phase == "shifted":
                    kind = "item"
                if phase == "rebound":
                    kind = "item" if block == 0 else "day"
                if phase == "mixed":
                    kind = {"day": "item", "item": "day", "both": "both"}[kind]
                d = int(rng.integers(0, 125))
                s = int(rng.integers(0, 993))
                yield (phase, 12*block + i, kind, *( (0,127) if kind == "item" else (d,d+3) ),
                       *( (0,1023) if kind == "day" else (s,s+31) ))


def mask(data, bounds):
    low, high, left, right = bounds
    return ((data["d"] >= low) & (data["d"] <= high) &
            (data["sku"] >= left) & (data["sku"] <= right))


def build(db, layout, path, queries, gold):
    order, size = LAYOUTS[layout]
    db.execute(f"""COPY (SELECT d,sku,qty FROM source ORDER BY {order})
                   TO ? (FORMAT PARQUET, COMPRESSION UNCOMPRESSED, ROW_GROUP_SIZE {size})""", [path])
    meta = db.execute("""
        SELECT row_group_id, MAX(row_group_num_rows),
               MAX(CASE WHEN path_in_schema='d' THEN stats_min_value::INT END),
               MAX(CASE WHEN path_in_schema='d' THEN stats_max_value::INT END),
               MAX(CASE WHEN path_in_schema='sku' THEN stats_min_value::INT END),
               MAX(CASE WHEN path_in_schema='sku' THEN stats_max_value::INT END),
               SUM(total_compressed_size)
        FROM parquet_metadata(?) GROUP BY 1 ORDER BY 1""", [path]).fetchall()
    assert all(g == i and n == size for i,(g,n,*_) in enumerate(meta)) and len(meta)*size == N
    groups, _, min_d, max_d, min_s, max_s, volume = np.asarray(meta).T
    rows = db.execute("""SELECT d,sku,qty FROM read_parquet(?,file_row_number=true)
                         ORDER BY file_row_number""", [path]).fetchnumpy()
    detail = []
    for query, expected in zip(queries, gold, strict=True):
        phase, i, kind, lo, hi, a, b = query
        candidate = (min_d <= hi) & (max_d >= lo) & (min_s <= b) & (max_s >= a)
        hit = mask(rows, (lo,hi,a,b))
        actual = hit.reshape(len(groups), size).any(axis=1)
        assert not np.any(actual & ~candidate)
        assert (int(hit.sum()), int(rows["qty"][hit].sum())) == expected
        if i < 3:
            sql = db.execute("""SELECT COUNT(*), SUM(qty) FROM read_parquet(?)
                                WHERE d BETWEEN ? AND ? AND sku BETWEEN ? AND ?""",
                             [path,lo,hi,a,b]).fetchone()
            assert sql == expected
        detail.append((layout,*query,*expected,int(actual.sum()),int(candidate.sum()),int(volume[candidate].sum())))
    return [(layout,*r) for r in meta], detail, Path(path).stat().st_size


def choose(costs, left, right):
    return min(LAYOUTS, key=lambda name: (sum(costs[name][left:right]), name))


def policies(costs, sizes):
    # Price each alternative with the same held-out queries and charge a full read + write.
    fixed = choose(costs["training"], 0, 48)
    result = []
    for phase in PHASES[1:]:
        trace = costs[phase]
        old = sum(trace[fixed])
        alternative = choose(trace, 0, PILOT)
        rewrite = 0 if alternative == fixed else sizes[fixed] + sizes[alternative]
        pilot = sum(trace[fixed][:PILOT])
        changed = pilot + rewrite + sum(trace[alternative][PILOT:])
        oracle = min(sum(trace[k]) + (0 if k == fixed else sizes[fixed]+sizes[k]) for k in LAYOUTS)
        assert 0 < oracle <= old and changed > 0
        assert alternative == choose({k: v[:PILOT] for k,v in trace.items()}, 0, PILOT)
        result.append((phase, fixed, alternative, old, pilot, rewrite, changed, old-changed,
                       round(100*(old-changed)/old, 2), oracle))
    return result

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


def draw(costs, plans):
    fig = figure("31    /    PARQUET LAYOUT", "What happens when item lookups replace date filters?",
                 "Each workload has 48 queries. A new sort order must repay the cost of reading and rewriting the file.")
    ax = fig.add_axes([.143,.235,.292,.408])
    ax.set_title("Candidate data per workload")
    indices = np.arange(len(ORDERS))
    for shift, phase, color in [(-.18,"stable",BLUE),(.18,"shifted",TEAL)]:
        values = [sum(costs[phase][k + "_2048"])/2**20 for k in ORDERS]
        ax.barh(indices + shift, values, height=.32, label=phase.title(), color=color)
    ax.set_yticks(indices, ["Arrival", "Day first", "Item first", "16-day bands"])
    ax.invert_yaxis()
    ax.grid(axis="x")
    ax.set_xlabel("Candidate MiB at 2,048 rows per group")
    ax.legend(loc="lower right", frameon=False, fontsize=10)
    bx = fig.add_axes([.560,.235,.378,.408])
    bx.set_title("Cumulative cost after the workload shifts")
    phase, old, new, _, _, rewrite, *_ = plans[2]
    track = costs[phase]
    static = np.asarray(track[old])
    adapted = np.array(track[new])
    adapted[:PILOT] = static[:PILOT]
    adapted[PILOT] += rewrite
    bx.axvline(PILOT, ymax=.7, color=MUTED, ls="--", lw=1.1)
    for v, label, c in [(static,"Keep layout",BLUE),(adapted,"Switch after 12 queries",TEAL)]:
        bx.plot(range(49), np.r_[0,np.cumsum(v)]/2**20, label=label, color=c, lw=2.5)
    bx.grid(axis="y")
    bx.set(xlabel="Queries completed", ylabel="Modeled MiB", xlim=(0,48), ylim=(0,None))
    bx.legend(loc="upper left", frameon=False, fontsize=10)
    save(fig, "The model counts candidate column chunks and one file rewrite. It excludes CPU, caches, metadata reads and elapsed time.")


def main():
    rng = np.random.default_rng(31001)
    d = rng.integers(0,128,N,dtype=np.int32)
    sku = (rng.integers(0,1024,N,dtype=np.int32) + d*7) % 1024
    qty = rng.integers(1,41,N,dtype=np.int32)
    source = dict(d=d,sku=sku,qty=qty)
    queries = list(workload())
    gold = []
    for q in queries:
        hit = mask(source,q[3:])
        gold.append((int(hit.sum()),int(qty[hit].sum())))
    blocks, evidence, sizes = [], [], {}
    costs = {p: {} for p in PHASES}
    with TemporaryDirectory() as folder, duckdb.connect() as db:
        db.execute("SET threads=1")
        db.execute("""CREATE TABLE source AS SELECT UNNEST(?) AS d, UNNEST(?) AS sku,
                      UNNEST(?) AS qty, UNNEST(range(?)) AS seq""", [d,sku,qty,N])
        for layout in LAYOUTS:
            path = str(Path(folder) / (layout + ".parquet"))
            meta, detail, sizes[layout] = build(db,layout,path,queries,gold)
            blocks.extend(meta)
            evidence.extend(detail)
            for p in PHASES:
                costs[p][layout] = [r[-1] for r in detail if r[1] == p]
    plans = policies(costs,sizes)
    write("row_groups.csv","layout group_id rows day_min day_max item_min item_max chunk_bytes",blocks)
    write("queries.csv","layout phase query_id filter day_min day_max sku_min sku_max rows units "
          "groups_with_matches candidate_groups candidate_bytes",evidence)
    write("workloads.csv","phase layout file_bytes candidate_bytes",
          [(p,k,sizes[k],sum(costs[p][k])) for p in PHASES for k in LAYOUTS])
    write("policies.csv","phase initial after_pilot keep_bytes pilot_bytes rewrite_bytes "
          "switch_bytes saved_bytes saved_pct best_single_layout_bytes",plans)
    draw(costs,plans)
    print(plans)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable verification")
    OUT.mkdir(exist_ok=True)
    main()
