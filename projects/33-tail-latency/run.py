"""Quantile rollups and exact threshold decisions across uneven service shards."""
from math import ceil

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

SIZES = (2000,1000,700,500,350,250,125,75)
N, LIMIT = sum(SIZES), 500
ALPHAS = (1, 5, 10)
REGIMES = ("spread", "concentrated", "near_limit")


def rank(n):
    return (99*n + 99)//100


def pooled(x):
    return int(np.partition(x,rank(len(x))-1)[rank(len(x))-1])


def sample(rng, regime):
    x = rng.integers(30,401,N,dtype=np.int32)
    stalls = int(rng.integers(20,87))
    if regime == "near_limit":
        # The top 100 observations straddle a strict fixed threshold.
        x[:stalls] = rng.integers(501,535,stalls)
        x[stalls:100] = rng.integers(465,501,100-stalls)
        rng.shuffle(x)
    else:
        if regime == "spread":
            where = rng.choice(N,stalls,replace=False)
        else:
            where = rng.choice(np.arange(sum(SIZES[:5]),sum(SIZES[:6])),stalls,replace=False)
        x[where] = rng.integers(510,1601,stalls)
    return np.split(x,np.cumsum(SIZES)[:-1])


def histogram(shards, percent):
    alpha = percent/100
    base = (1+alpha)/(1-alpha)
    # Use explicit bucket edges to keep the endpoint convention visible.
    upper = base**np.arange(ceil(np.log(2000)/np.log(base))+1)
    def encode(x):
        assert np.all((x >= 1) & (x <= 2000))
        return np.bincount(np.searchsorted(upper,x,side="left"),minlength=len(upper))

    parts = [encode(x) for x in shards]
    bins = sum(parts)
    assert np.array_equal(bins, sum(reversed(parts)))
    assert np.array_equal(bins, encode(np.concatenate(shards)))
    assert np.array_equal(bins, sum(parts[::2])+sum(parts[1::2]))
    k = np.searchsorted(bins.cumsum(), rank(int(bins.sum())))
    lo, hi = upper[k]/base, upper[k]
    estimate = 2*hi/(1+base)
    # Packed uint32 group count followed by (uint32 index, uint32 frequency) pairs.
    size = sum(4+8*np.count_nonzero(b) for b in parts)
    return estimate, lo, hi, size


def exact_alert(shards):
    n = sum(map(len,shards))
    over = sum(int(np.count_nonzero(x>LIMIT)) for x in shards)
    return over > n-rank(n)


def evaluate(shards, regime, index):
    values = np.concatenate(shards)
    ordered = np.sort(values)
    truth = pooled(values)
    assert truth == ordered[rank(N)-1]
    event = truth > LIMIT
    assert exact_alert(shards) == event
    rows = []

    def add(method, estimate, size, alert=None, repeat=False):
        if estimate is None:
            rel, distance, display = "", "", ""
        else:
            rel = round(100*abs(estimate/truth-1),6)
            # Rank distance from the full interval of attainable tied ranks.
            low, high = np.searchsorted(ordered,estimate), np.searchsorted(ordered,estimate,side="right")
            distance = round(100*max(0,low-rank(N),rank(N)-high)/N,6)
            display = round(estimate,6)
        decision = bool(estimate > LIMIT) if alert is None else alert
        rows.append((regime,index,method,truth,display,rel,distance,int(event),int(decision),
                     int(event and not decision),int(decision and not event),size,int(repeat)))

    add("raw",truth,4*N)
    avg = sum(len(x)*pooled(x) for x in shards)/N
    add("weighted",avg,8*len(shards))
    add("counters",None,8*len(shards),exact_alert(shards))
    for percent in ALPHAS:
        estimate, low, high, size = histogram(shards,percent)
        assert low < truth <= high and abs(estimate/truth-1) <= percent/100 + 1e-12
        add(f"log_{percent}",estimate,size)
        if percent == 5:
            uncertain = low < LIMIT < high
            decision = exact_alert(shards) if uncertain else low >= LIMIT
            assert decision == event
            add("guarded_5",estimate,size+(8*len(shards) if uncertain else 0),decision,uncertain)
    return rows


def summarize(data):
    summary = []
    for regime in (*REGIMES,"all"):
        for method in dict.fromkeys(r[2] for r in data):
            subset = [r for r in data if r[2]==method and regime in (r[0],"all")]
            def mean(col):
                return round(float(np.mean([r[col] for r in subset])),4)
            peak = max(r[5] for r in subset)
            summary.append((regime,method,len(subset),sum(r[7] for r in subset),
                            sum(r[9] for r in subset),sum(r[10] for r in subset),
                            mean(5) if peak != "" else "",peak,mean(6) if peak != "" else "",
                            mean(11),sum(r[12] for r in subset)))
    return summary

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
    overall = {r[1]: r for r in summary if r[0]=="all"}
    fig = figure("33    /    TAIL LATENCY", "A fixed p99 alert needs only two counts per shard",
                 "Across 360 synthetic windows, eight shards report the sample size and the number of requests above 500 ms.")
    methods = ["weighted","log_10","log_5","log_1","guarded_5","counters"]
    labels = ["Weighted p99", "10% bins", "5% bins", "1% bins", "Guarded 5%", "Two counts"]
    left = fig.add_axes([.151,.223,.337,.414])
    left.set_title("Incorrect alerts across all windows")
    miss = [overall[m][4] for m in methods]
    false = [overall[m][5] for m in methods]
    left.barh(range(6),miss,height=.54,color=RUST,label="Missed")
    left.barh(range(6),false,height=.54,left=miss,color=BLUE,label="False alarm")
    for i,n in enumerate(np.add(miss,false)):
        left.text(n+2,i,str(n),va="center",weight="bold",size=10)
    left.set_yticks(range(6),labels)
    left.set(xlabel="Windows",ylim=(5.6,-.6),xlim=(0,max(np.add(miss,false))*1.22))
    left.grid(axis="x")
    left.legend(frameon=False,loc="lower right",fontsize=10)
    right = fig.add_axes([.625,.223,.315,.414])
    right.set_title("Payload per window")
    sizes = [overall[m][9] for m in methods]
    right.barh(range(6),sizes,height=.54,color=TEAL)
    for i,n in enumerate(sizes):
        right.text(n+max(sizes)*.018,i,f"{n:,.0f}",va="center",weight="bold",size=10)
    right.set_yticks(range(6),labels)
    right.set(xlabel="Mean packed bytes",ylim=(5.6,-.6),xlim=(0,max(sizes)*1.3))
    right.grid(axis="x")
    save(fig, "Raw values take 20,000 bytes per window. Counts answer one threshold. A guarded histogram also estimates the percentile.")


def main():
    rng = np.random.default_rng(33001)
    data, endpoints = [], []
    for regime in REGIMES:
        for i in range(120):
            shards = sample(rng,regime)
            data.extend(evaluate(shards,regime,i))
            for j,x in enumerate(shards):
                endpoints.append((regime,i,j,len(x),int(sum(x>LIMIT)),pooled(x)))
    for n in (0,50,51,N):
        edge = np.full(N,500)
        edge[:n] = 501
        assert exact_alert([edge]) == (pooled(edge)>LIMIT) == (n>50)
    summary = summarize(data)
    write("shards.csv","regime window shard requests over_limit local_p99_ms",endpoints)
    write("windows.csv","regime window method truth_ms estimate_ms relative_error_pct "
          "rank_distance_pp true_alert alert missed false_alarm bytes second_pass",data)
    write("summary.csv","regime method windows alerts missed false_alarms mean_error_pct "
          "max_error_pct mean_rank_distance_pp mean_bytes second_passes",summary)
    draw(summary)
    print((OUT / "summary.csv").read_text(encoding="utf-8"))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable verification")
    OUT.mkdir(exist_ok=True)
    main()
