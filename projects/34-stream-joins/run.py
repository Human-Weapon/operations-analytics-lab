"""Two-input interval joins with asymmetric stalls, retries and bounded late data."""
from collections import defaultdict, namedtuple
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

Event = namedtuple("Event", "side job event_id at arrival")
WINDOW = 12
START, RESUME = 160, 220
T = 390
MODES = ("normal","queued","overtake")
POLICIES = ("minimum","maximum","directional")
DELAYS = (4,16,64)


def generate():
    rng = Random(34001)
    events = []
    for t in range(340):
        for _ in range(rng.randint(4,9)):
            job = len(events)+1
            events.append(Event(0,job,job,t,t+rng.randrange(4)))
            times = []
            if rng.random() > .09:
                first = t+rng.randint(0,WINDOW)
                times.append(first)
                if rng.random() < .22:
                    times.append(first+rng.randint(1,7))
            if rng.random() < .12:
                times.append(t+WINDOW+1)
            for at in times:
                events.append(Event(1,job,len(events)+1,at,at+rng.randrange(4)))
    return events


def distort(events, mode):
    result = []
    for e in events:
        minute = e.arrival
        if e.side == 1 and minute >= START:
            # The queue drains at four original source minutes per wall-clock minute.
            catch_up = RESUME+(minute-START)//4
            if mode == "queued" or (mode == "overtake" and minute < RESUME):
                minute = max(minute, catch_up)
        result.append(e._replace(arrival=minute))
    assert all(e.at <= e.arrival < T for e in result)
    return result


def complete(events):
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE events(side,job,id,at,arrival)")
        db.executemany("INSERT INTO events VALUES(?,?,?,?,?)",events)
        rows = list(db.execute("""SELECT a.job,b.id FROM events a LEFT JOIN events b
          ON b.side=1 AND a.job=b.job AND b.at BETWEEN a.at AND a.at+?
          WHERE a.side=0""", (WINDOW,)))
        return {r for r in rows if r[1] is not None}, {job for job,b in rows if b is None}


def replay(events, policy, delay, stop=T):
    arrivals = defaultdict(list)
    for e in events:
        arrivals[e.arrival].append(e)
    latest = [-1,-1]
    progress = [-1,-1]
    commands, replies, alerts = {}, defaultdict(list), {}
    pairs, matched = set(), set()
    log, dropped = [], [0,0]

    def link(order, reply):
        if order.at <= reply.at <= order.at+WINDOW:
            pairs.add((order.job,reply.event_id))
            matched.add(order.job)

    for t in range(stop+1):
        for e in arrivals[t]:
            latest[e.side] = max(latest[e.side],e.at)
            if e.at <= progress[e.side]:
                dropped[e.side] += 1
            elif e.side == 0:
                commands[e.job] = e
                for reply in replies.get(e.job,()):
                    link(e,reply)
            else:
                replies[e.job].append(e)
                if e.job in commands:
                    link(commands[e.job],e)
        individual = [max(-1,x-delay) for x in latest]
        if policy == "minimum":
            progress = [min(individual)]*2
        elif policy == "maximum":
            progress = [max(individual)]*2
        else:
            progress = individual
        if t == T:  # Explicit end markers from both finite sources.
            progress = [T,T]
        for job, order in list(commands.items()):
            if order.at + WINDOW <= progress[1]:
                if job not in matched:
                    alerts[job] = t
                del commands[job]
                matched.discard(job)
        for job, group in list(replies.items()):
            keep = [e for e in group if e.at > progress[0]]
            if keep:
                replies[job] = keep
            else:
                del replies[job]
        log.append((t,*progress,len(commands),sum(map(len,replies.values())),*dropped))
    return pairs, alerts, log


def analysis():
    base = generate()
    expected, absent = complete(base)
    starts = {e.job:e.at for e in base if e.side==0}
    assert any(e.side and e.at==starts[e.job]+WINDOW and (e.job,e.event_id) in expected for e in base)
    assert all((e.job,e.event_id) not in expected for e in base if e.at>starts[e.job]+WINDOW)
    summary, trace, decisions, inputs = [], [], [], []
    for mode in MODES:
        events = distort(base,mode)
        inputs.extend((mode,*e) for e in events)
        assert complete(events) == (expected,absent)
        for delay in DELAYS:
            for policy in POLICIES:
                pairs, alerts, log = replay(events,policy,delay)
                assert pairs <= expected and absent <= alerts.keys()
                assert {j for j,_ in pairs} == starts.keys()-alerts.keys()
                assert log[-1][3:6] == (0,0,0)
                # Neither future data nor order inside a micro-batch may alter decisions so far.
                cutoff = RESUME+6
                prefix = [e for e in reversed(events) if e.arrival <= cutoff]
                _, early, history = replay(prefix,policy,delay,stop=cutoff)
                assert early == {job:t for job,t in alerts.items() if t <= cutoff}
                assert history == log[:cutoff+1]
                if delay == 64 or mode == "normal" or (mode == "queued" and policy != "maximum"):
                    assert pairs == expected and alerts.keys() == absent
                states = [r[3]+r[4] for r in log]
                waits = sorted(alerts[j]-starts[j]-WINDOW for j in absent)
                assert min(waits)>=0
                p95 = waits[(95*len(waits)+99)//100-1]
                summary.append((mode,policy,delay,len(starts),len(expected),len(expected-pairs),
                                len(absent),len(alerts)-len(absent),p95,max(waits),max(states),
                                sum(states),log[-1][-1]))
                trace.extend((mode,policy,delay,*r) for r in log)
                decisions.extend((mode,policy,delay,job,starts[job]+WINDOW,t,int(job not in absent))
                                 for job,t in sorted(alerts.items()))
    return summary,trace,decisions,inputs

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


def draw(summary,trace):
    fig = figure("34    /    TWO-STREAM JOINS", "An idle acknowledgment feed changes when a job looks missing",
                 "The acknowledgment queue stops for 60 minutes. All policies use four minutes of allowed lateness.")
    ax = fig.add_axes([.082,.246,.396,.397])
    ax.set_title("Buffered events during an ordered recovery")
    ax.axvspan(START,RESUME,color="#ECEFF0")
    chosen = [("minimum",BLUE,"Minimum"),("maximum",RUST,"Maximum"),("directional",TEAL,"Directional")]
    for p,color,label in chosen:
        rows = [r for r in trace if r[:3] == ("queued",p,4)]
        ax.plot([r[3] for r in rows],[r[6]+r[7] for r in rows],lw=1.8,label=label,color=color)
    ax.set(xlim=(120,280),ylim=(0,None),xlabel="Processing minute",ylabel="Retained input rows")
    ax.grid(axis="y")
    ax.legend(loc="upper left",fontsize=9,frameon=False)
    bx = fig.add_axes([.607,.246,.332,.397])
    bx.set_title("False alerts after the interruption")
    y = np.arange(3)
    for k,(mode,color,label) in enumerate([("queued",BLUE,"Queue first"),("overtake",RUST,"New data first")]):
        v = [next(r[7] for r in summary if r[:3]==(mode,p,4)) for p,_,_ in chosen]
        bx.barh(y-.18+.36*k,v,height=.32,color=color,label=label)
        for i,n in enumerate(v):
            bx.text(n+3,i-.18+.36*k,str(n),weight="bold",size=10,va="center")
    bx.set_yticks(y,[x[2] for x in chosen])
    bx.set(ylim=(2.55,-.55),xlim=(0,1.2*max(r[7] for r in summary)),xlabel="Incorrect missing-job alerts")
    bx.grid(axis="x")
    bx.legend(frameon=False,ncol=2,fontsize=9,loc="upper center",bbox_to_anchor=(.5,-.21))
    save(fig, "The shaded interval marks the pause. The complete SQL join gives each policy the same expected matches and missing jobs.")


def main():
    summary,trace,alerts,inputs = analysis()
    write("summary.csv","recovery policy lateness jobs valid_pairs lost_pairs true_absences "
          "false_alerts p95_wait_min max_wait_min peak_rows row_minutes dropped_acks",summary)
    write("timeline.csv","recovery policy lateness minute command_watermark ack_watermark "
          "commands acks dropped_commands dropped_acks",trace)
    write("alerts.csv","recovery policy lateness job deadline alert_minute false_alert",alerts)
    write("inputs.csv","recovery side job event_id event_minute arrival_minute",inputs)
    draw(summary,trace)
    print((OUT / "summary.csv").read_text(encoding="utf-8"))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable verification")
    OUT.mkdir(exist_ok=True)
    main()
