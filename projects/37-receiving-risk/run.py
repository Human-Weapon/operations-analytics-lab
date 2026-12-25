"""Finite-lot inspection. Optimize two-stage plans, then stress imperfect detection."""
from itertools import product
from math import ceil, comb
from scipy.stats import hypergeom, binom
from scipy.optimize import brentq
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent / "results"
INK, TEAL, RUST, GRAY = "#102f44", "#00736c", "#b54c2c", "#50687a"


def save(name, header, rows):
    OUT.mkdir(exist_ok=True)
    with (OUT / (name + ".csv")).open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header.split())
        for row in rows:
            writer.writerow([round(float(v), 8) if isinstance(v, (float, np.floating)) else v for v in row])


def canvas(label, title, sub):
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 6.4))
    fig.subplots_adjust(left=.085, right=.955, bottom=.23, top=.69, wspace=.33)
    fig.text(.045, .924, label.upper() + "    /    SYNTHETIC STUDY", color=TEAL, weight="bold", size=10)
    fig.text(.045, .831, title, color=INK, weight="bold", size=20)
    fig.text(.045, .764, sub, color=GRAY, size=11.5)
    for ax in axes:
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, colors=GRAY, labelsize=10)
        ax.grid(axis="y", color="#dfebef")
        ax.set_axisbelow(True)
    return fig, *axes


def finish(fig, note, foot):
    fig.text(.045, .082, note, color=INK, weight="bold", size=10.7)
    fig.text(.045, .035, foot, color=GRAY, size=9.6)
    fig.savefig(OUT / "decision.png", dpi=130, metadata={"Software": "Matplotlib"})
    plt.close(fig)

N, GOOD, BAD = 400, 4, 32


def exact(d, first, extra, early, final):
    # Combinatorial recheck independent of SciPy's CDF.
    denominator = comb(N, first)
    chance, expected = 0., float(first)
    for i in range(max(0, first-(N-d)), min(first, d, final)+1):
        prob = comb(d,i)*comb(N-d,first-i)/denominator
        if i > early:
            expected += prob*extra
            second = sum(comb(d-i,j)*comb(N-first-d+i,extra-j)
                         for j in range(min(final-i, extra)+1)) / comb(N-first,extra)
            prob *= second
        chance += prob
    return chance, expected


def grid():
    fixed, plans = [], []
    for n in range(1,N+1):
        c = int(hypergeom.ppf(.95,N,GOOD,n))
        pg,pb = hypergeom.cdf(c,N,[GOOD,BAD],n)
        if pg>=.95-1e-12 and pb<=.10+1e-12:
            fixed=[n,0,c,c,pg,pb,n,n,n]
            break
    for n,m in product(range(10,71,5), repeat=2):
        x=np.arange(7)
        defects=np.array([GOOD,BAD])[:,None]
        first=hypergeom.pmf(x,N,defects,n)
        for c in range(1,7):
            joint=hypergeom.cdf(c-x,N-n,np.maximum(defects-x,0),m)*first
            for a in range(c):
                pa=first[:,:a+1].sum(axis=1)+joint[:,a+1:c+1].sum(axis=1)
                asn=n+m*first[:,a+1:c+1].sum(axis=1)
                if pa[0]>=.95-1e-12 and pa[1]<=.10+1e-12:
                    plans.append([n,m,a,c,*pa,*asn,.75*asn[0]+.25*asn[1]])
    return fixed,sorted(plans,key=lambda p:(p[-1],p[0]+p[1],p[:4]))


def main():
    fixed, plans=grid()
    best=plans[0]
    hdr="n1 n2 accept_early accept_final good_pass bad_pass good_asn bad_asn weighted_asn"
    save('candidates',hdr,plans)
    save('policies','plan '+hdr,[['single',*fixed],['double',*best]])
    assert best[-1]<fixed[-1] and best[0]+best[1]<=N
    # All lot compositions, including degenerate endpoints.
    rows=[]
    for name,p in zip(['single','double'],[fixed,best]):
        curve=np.array([exact(d,*p[:4]) for d in range(N+1)])
        assert np.allclose(curve[[GOOD,BAD]].T.ravel(),p[4:8])
        assert np.max(np.diff(curve[:,0])) < 1e-10
        assert np.allclose(curve[[0,-1],0],[1,0])
        assert np.min(curve[:,1])>=p[0] and np.max(curve[:,1])<=sum(p[:2])+1e-8
        rows.extend([[name,d,*row] for d,row in enumerate(curve)])
    save('operating_curve','plan defects accept_probability mean_inspected',rows)
    # Split a random sample without replacement, then thin true detections independently.
    rng=np.random.default_rng(37121)
    n,m,a,c=best[:4]
    trials=80000
    stress=[]
    # Pre-label each defective independently as detectable. Conditional on this
    # count, the first sample and stopping rule follow the exact finite-lot curve.
    def missed(d, sensitivity):
        return binom.pmf(np.arange(d+1),d,sensitivity) @ curve[:d+1,0]

    gate=brentq(lambda s: missed(BAD,s)-.10,0.,1.)
    assert abs(missed(BAD,gate)-.10)<1e-10 and missed(GOOD,gate)>=.95
    # Rounding to nearest can put the published sensitivity below the risk limit.
    scale = 10**8
    tick = ceil(gate * scale)
    threshold = tick / scale
    good, bad = missed(GOOD, threshold), missed(BAD, threshold)
    assert good >= .95 and bad <= .10 < missed(BAD, (tick-1) / scale)
    save('gate','minimum_sensitivity good_pass bad_pass',
         [[f'{threshold:.8f}', f'{good:.12f}', f'{bad:.12f}']])
    for d in (GOOD,BAD):
        first=rng.hypergeometric(d,N-d,n,trials)
        second=rng.hypergeometric(d-first,N-n-d+first,m)
        for sensitivity in (1.,.95,.9,.8):
            f=rng.binomial(first,sensitivity)
            s=rng.binomial(second,sensitivity)
            keep=(f<=a)|((f<=c)&(f+s<=c))
            v=keep.mean()
            se=np.sqrt(v*(1-v)/trials)
            target=missed(d,sensitivity)
            assert abs(v-target) < 5*se+1e-4
            stress.append([d,sensitivity,v,se,n+m*((a<f)&(f<=c)).mean(),target])
    save('detection','defects sensitivity pass_rate mc_se mean_inspected exact_pass',stress)
    sensitivity=[]
    for w in (0,.25,.5,.75,1):
        q=min(plans,key=lambda p:w*p[6]+(1-w)*p[7])
        sensitivity.append([w,*q[:4],w*q[6]+(1-w)*q[7],w*best[6]+(1-w)*best[7]])
    save('mix','good_fraction n1 n2 early final best_asn frozen_asn',sensitivity)
    fig,l,r=canvas('37    /    Receiving inspection','How many units should receiving inspect?',
                   'Lots of 400 units. Accept at least 95% of lots with 4 defects and at most 10% of lots with 32 defects.')
    for name,color in [('single',GRAY),('double',TEAL)]:
        data=np.array([x[1:] for x in rows if x[0]==name and x[1]<=60])
        l.plot(data[:,0],100*data[:,1],label=name.title(),color=color,lw=2.6)
        r.plot(data[:,0],data[:,2],color=color,lw=2.6)
    for ax in (l,r):
        ax.set_xlabel('Defective units per lot')
        for d in [GOOD,BAD]:
            ax.axvline(d,ls=':',color=GRAY,alpha=.6)
    l.scatter([GOOD,BAD],[95,10],color=RUST,zorder=5, label='Risk limits')
    l.legend(frameon=False)
    l.set_title('Acceptance probability, %',loc='left',color=INK,weight='bold')
    r.set_title('Expected number inspected',loc='left',color=INK,weight='bold')
    r.set_ylim(0,max(n+m,fixed[0])+6)
    accept="zero" if a==0 else f"{a} or fewer"
    finish(fig,f"Inspect {n} units first. Accept at {accept} defects, reject above {c}, otherwise check {m} more and accept at most {c} in total.",
           f"At 90% detection sensitivity, about {stress[6][2]*100:.1f}% of the 32-defect lots pass in simulation. Validate detection before changing the plan.")
    print(fixed, best, len(plans),stress[6],sensitivity[0])


if __name__ == '__main__':
    main()
