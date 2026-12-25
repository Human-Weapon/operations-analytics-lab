"""Release control for a synthetic reentrant factory. All event times are integer minutes."""
import csv
import heapq
from collections import deque
from pathlib import Path
from typing import NamedTuple

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


OUT = Path(__file__).resolve().parent / "results"
N = 120
# Each machine is a single server. B is revisited two or three times.
ROUTES = (("A", "B", "C", "B", "D"), ("A", "B", "C", "B", "A", "B", "D"))
NOMINAL = ((18, 21, 27, 22, 16), (17, 22, 24, 21, 16, 21, 15))
LOAD = tuple(sum(n for m,n in zip(route,times) if m=="B")
             for route,times in zip(ROUTES,NOMINAL))
SPLITS = {"design": (25000, 32, 670), "test": (25100, 80, 670), "stress": (25200, 48, 380)}
FIELDS = "plant_min gate_min customer_min customer_p95_min late_pct tardy_min wip output_per_day cost_usd"


def save(name, fields, rows):
    with (OUT/name).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields.split())
        for row in rows:
            w.writerow([round(float(x), 6) if isinstance(x,(float,np.floating)) else x for x in row])


class Campaign(NamedTuple):
    kind: tuple
    arrival: tuple
    due: tuple
    service: list
    down: tuple


def generate(seed, up):
    rng = np.random.default_rng(seed)
    kind = tuple(map(int, rng.random(N) < .36))
    arrival = tuple(map(int, np.r_[0, np.cumsum(rng.gamma(1.5, 42, N-1).round().astype(int))]))
    due = tuple(a + (360 if k==0 else 480) for a,k in zip(arrival, kind))
    service = []
    for k in kind:
        times = np.clip(rng.lognormal(-.045,.3,len(ROUTES[k])),.45,1.90)
        service.append(tuple(map(int,np.rint(times * NOMINAL[k]))))
    down = []
    t = 0
    while t < 30000:
        start = t + int(rng.integers(int(.6*up),int(1.4*up)))
        t = start + int(rng.integers(55,131))
        down.append((start,t))
    return Campaign(kind,arrival,due,service,tuple(down))


def finish(start, duration, down):
    # Interrupt and resume without losing processing already completed.
    end = start+duration
    for a,b in down:
        if a >= end:
            break
        if b > start:
            end += b-max(a,start)
    return end


def simulate(day, mode, cap, trace=False):
    n = len(day.kind)
    # Events at one instant are batched before a release or machine assignment.
    events = [(at,j,-1) for j,at in enumerate(day.arrival)]
    heapq.heapify(events)
    gate = deque()
    lines = {m:deque() for m in "ABCD"}
    busy = set()
    release, done = [-1]*n, [-1]*n
    jobs = load = area = outside_area = previous = 0
    operations = []
    while events:
        t = events[0][0]
        area += jobs*(t-previous)
        outside_area += len(gate)*(t-previous)
        previous = t
        while events and events[0][0] == t:
            _,j,i = heapq.heappop(events)
            if i == -1:
                gate.append(j)
                continue
            k = day.kind[j]
            m = ROUTES[k][i]
            busy.remove(m)
            if m=="B":
                load -= NOMINAL[k][i]
            if i+1==len(ROUTES[k]):
                done[j] = t
                jobs -= 1
            else:
                lines[ROUTES[k][i+1]].append((j,i+1))
        while gate:
            j = gate[0]
            work = LOAD[day.kind[j]]
            if mode=="count" and jobs+1>cap:
                break
            if mode=="work" and load+work>cap:
                break
            gate.popleft()
            release[j] = t
            load += work
            jobs += 1
            lines["A"].append((j,0))
        assert jobs >= 0 and load >= 0
        assert mode!="count" or jobs<=cap
        assert mode!="work" or load<=cap
        for m, queue in lines.items():
            if m in busy or not queue:
                continue
            j, i = queue.popleft()
            length = day.service[j][i]
            end = finish(t,length,day.down) if m=="B" else t+length
            busy.add(m)
            heapq.heappush(events,(end,j,i))
            if trace:
                operations.append((j,i,m,t,length,end))
    assert not (jobs or load or gate or busy or any(lines.values()))
    assert all(0<=a<=r<d for a,r,d in zip(day.arrival, release, done))
    assert max(done) <= day.down[-1][1]
    inside = np.subtract(done,release)
    outside = np.subtract(release,day.arrival)
    delivery = np.subtract(done,day.arrival)
    late = np.maximum(0,np.subtract(done,day.due))
    assert inside.sum()==area and outside.sum()==outside_area
    assert np.array_equal(inside+outside, delivery)
    # Integer cents accrue on different clocks, counted once per order.
    cost = (inside*8 + outside + late*20 + (late>0)*7500).sum()/100
    values = (inside.mean(),outside.mean(),delivery.mean(),sorted(delivery)[(95*n-1)//100],
              100*(late>0).mean(),late.mean(),area/previous,n*1440/previous,cost/n)
    return values, release, done, operations


def verify(day, info):
    metrics, released, completed, records = info
    last = {m:0 for m in "ABCD"}
    at = list(released)
    step = [0]*len(at)
    for j,i,m,start,length,end in records:
        assert i==step[j] and m==ROUTES[day.kind[j]][i] and length==day.service[j][i]
        assert start >= max(last[m],at[j])
        pause = sum(max(0,min(end,b)-max(start,a)) for a,b in day.down) if m=="B" else 0
        assert end-start-pause==length
        last[m] = at[j] = end
        step[j] += 1
    assert at==completed and all(i==len(ROUTES[k]) for i,k in zip(step,day.kind))
    assert sorted(released)==released
    assert np.isclose(metrics[6],metrics[7]*metrics[0]/1440)


def inputs(split):
    base, repetitions, up = SPLITS[split]
    return [generate(base+i,up) for i in range(repetitions)]


def tune():
    campaigns = inputs("design")
    options = [("push",0)] + [("count",n) for n in [2,3,4,5,6,8,10,12]] + [
        ("work",n) for n in [110,150,190,230,270,320,400,480]]
    scores = {}
    for option in options:
        scores[option] = np.array([simulate(day,*option)[0] for day in campaigns]).mean(axis=0)
    save("selection.csv","mode cap "+FIELDS, ((*key,*row) for key,row in scores.items()))
    selected = {"push": ("push",0)}
    selected["plant_only"] = min((o for o in options if o[0]=="count"), key=lambda o:scores[o][0])
    for mode in ("count","work"):
        selected[mode] = min((option for option in options if option[0]==mode),
                             key=lambda x: (round(scores[x][-1],8),x[1]))
    return selected


def benchmark(selected):
    rows, results, paired = [], [], []
    rng = np.random.default_rng(25300)
    for split in ("test","stress"):
        paths = inputs(split)
        indexes = rng.integers(len(paths),size=(4000,len(paths)))
        scores_by_rule = {}
        for rule, (mode,cap) in selected.items():
            scores = []
            for i, day in enumerate(paths):
                info = simulate(day,mode,cap,trace=True)
                verify(day,info)
                scores.append(info[0])
                rows.append((split,i,rule,mode,cap,*info[0]))
            values = np.array(scores)
            results.append((split,rule,mode,cap,*values.mean(axis=0)))
            scores_by_rule[rule] = values
            references = [] if rule=="push" else ["push"]
            if rule=="work":
                references.append("count")
            for reference in references:
                diff = values-scores_by_rule[reference]
                lo, hi = np.quantile(diff[indexes].mean(axis=1),[.025,.975],axis=0)
                for j, metric in enumerate(FIELDS.split()):
                    paired.append((split,reference,rule,metric,diff[:,j].mean(),lo[j],hi[j],
                                   int((diff[:,j]>0).sum())))
    save("paths.csv","split campaign policy mode cap "+FIELDS,rows)
    save("summary.csv","split policy mode cap "+FIELDS,results)
    save("paired.csv","split reference policy metric difference low_95 high_95 positive_paths",paired)
    return results


def evidence(selected):
    day = generate(SPLITS["test"][0],SPLITS["test"][2])
    save("lots.csv","lot product order_min due_min nominal_b_min",
         ((j,k,a,d,LOAD[k]) for j,(k,a,d) in enumerate(zip(day.kind,day.arrival,day.due))))
    save("outages.csv","b_stop_min b_resume_min",day.down)
    rows, jobs = [], []
    for key, policy in selected.items():
        _, release, done, steps = simulate(day,*policy,trace=True)
        rows.extend((key,*row) for row in steps)
        jobs.extend((key,j,r,d) for j,(r,d) in enumerate(zip(release,done)))
    save("steps.csv","policy lot step machine assigned_min service_min finish_min",rows)
    save("timing.csv","policy lot release_min completed_min",jobs)
    # With a one-lot limit, a direct serial clock gives every completion exactly.
    _, release, done, _ = simulate(day,"count",1)
    tick = 0
    closed = {t for a,b in day.down for t in range(a,b)}
    for j,k in enumerate(day.kind):
        tick = max(day.arrival[j],tick)
        assert release[j] == tick
        for m,minutes in zip(ROUTES[k],day.service[j]):
            while minutes:
                if m!="B" or tick not in closed:
                    minutes -= 1
                tick += 1
        assert done[j] == tick


def draw(results):
    ink, blue, teal, gray, rust = "#152D42", "#366F9F", "#04786C", "#536679", "#B64832"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink})
    data = {r[1]:r[4:] for r in results if r[0]=="test"}
    fig = plt.figure(figsize=(13,6.3),facecolor="white")
    fig.text(.05,.92,"PRODUCTION CONTROL    /    REENTRANT FACTORY",color=teal,weight="bold")
    fig.text(.05,.834,"A faster shop floor can hide a longer customer wait",size=20,weight="bold")
    fig.text(.05,.758,"Mean order-to-completion time in minutes",color=gray,size=12)
    fig.text(.49,.758,"■  Before release",color=rust,weight="bold")
    fig.text(.657,.758,"■  In the plant",color=blue,weight="bold")
    fig.text(.946,.669,"Late orders",ha="right",color=gray,weight="bold")
    ax = fig.add_axes([.05,.23,.9,.45])
    ax.axis("off")
    ax.set(xlim=(-285,1120),ylim=(3.6,-.5))
    for i, (name, label) in enumerate([("push","Immediate release"),("plant_only","Two lots"),
                                       ("count","Four lots"),("work","150 min of B work")]):
        inside, gate, total, p95, late = data[name][:5]
        ax.text(-285,i,label,va="center",weight="bold" if name=="work" else "normal")
        for offset, width, color in [(0,gate,rust),(gate,inside,blue)]:
            ax.barh(i,width,left=offset,color=color,height=.57)
            if width > 58:
                ax.text(offset+width/2,i,f"{width:.0f}",va="center",ha="center",color="white",weight="bold")
        ax.text(total+18,i,f"{total:.0f} min",weight="bold",va="center")
        ax.text(1115,i,f"{late:.1f}%",weight="bold",ha="right",va="center",color=teal if name=="work" else ink)
    fig.text(.05,.121,"The workload rule counts nominal minutes still owed to machine B, including future visits.",
             weight="bold")
    fig.text(.05,.055,"80 simulated test campaigns with 120 lots each. All rules face identical order streams, "
             "processing times and outages.",color=gray,size=10)
    fig.savefig(OUT/"decision.png",dpi=140,metadata={"Software":"Matplotlib"})
    plt.close(fig)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    OUT.mkdir(exist_ok=True)
    assert finish(0,5,[(5,10)])==5 and finish(5,3,[(5,10)])==13
    assert finish(3,9,[(4,9),(12,14)])==19
    selected = tune()
    results = benchmark(selected)
    evidence(selected)
    draw(results)
    print((OUT/"summary.csv").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
