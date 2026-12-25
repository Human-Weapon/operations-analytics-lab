"""A shift-level false alarm budget for a persistent production signal."""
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

STEPS, BEFORE, N = 96, 48, 6000
FIT = .72


def series(seed, rho, n=N):
    z = np.random.default_rng(seed).standard_normal((STEPS+1,n))
    x = z.copy()
    for j in range(1,len(x)):
        x[j] = rho*x[j-1]+np.sqrt(1-rho*rho)*z[j]
    assert np.allclose((x[1:]-rho*x[:-1])/np.sqrt(1-rho*rho), z[1:])
    return x


def score(x, method):
    if method=='Residual':
        y = (x[1:]-FIT*x[:-1])/np.sqrt(1-FIT**2)
        k = .5*np.sqrt((1-FIT)/(1+FIT))
    elif method=='Peak':
        return x[1:]
    else:
        y, k = x[1:], .5
    # One-sided CUSUM as a rise above the smallest previous cumulative sum.
    s = (y-k).cumsum(axis=0)
    c = s-np.minimum(0, np.minimum.accumulate(s, axis=0))
    single = 0.
    for q, expected in zip(y[:,0], c[:,0]):
        single=max(0,single+q-k)
        assert abs(single-expected)<1e-10
    return c


def flags(s, cutoff):
    crosses=s>cutoff
    return np.where(crosses.any(axis=0),crosses.argmax(axis=0)+1,STEPS+1)


def main():
    methods=['IID','Raw','Residual','Peak']
    cal=[]
    for i,method in enumerate(methods):
        rho=0 if method=='IID' else FIT
        maxima=score(series(38100+i,rho,12000),method).max(axis=0)
        threshold=np.sort(maxima)[11399]
        assert (maxima>threshold).sum()==600
        cal.append([method,rho,12000,threshold])
    save('thresholds','method calibration_rho simulations limit',cal)
    results, paths, comparisons=[],[],[]
    for j,rho in enumerate((.4,FIT,.9)):
        null=series(38110+j,rho)
        assert abs(np.corrcoef(null[1:].ravel(),null[:-1].ravel())[0,1]-rho)<.01
        for change in (0,.5,1.,1.5):
            sample=null.copy()
            sample[BEFORE+1:]+=change
            alarms={}
            for method,_,_,h in cal:
                s=score(sample,method)
                first=flags(s,h)
                alarms[method]=first
                early=first<=BEFORE
                hit=(first>BEFORE)&(first<=STEPS)
                if change==0:
                    paths.append((rho,method,early.copy()))
                else:
                    assert np.array_equal(early, next(v for r,m,v in paths if r==rho and m==method))
                timely=hit&(first<=BEFORE+12)
                lag=np.minimum(first[~early]-BEFORE,STEPS-BEFORE+1)
                results.append([rho,change,method,N,int(early.sum()),int(hit.sum()),int((first>STEPS).sum()),
                                (first<=STEPS).mean(),timely.mean(),timely.sum()/(~early).sum(),lag.mean()])
                assert early.sum()+hit.sum()+(first>STEPS).sum()==N
            if change:
                for competitor in ('Raw','Peak'):
                    def fast(k):
                        return ((alarms[k]>BEFORE)&(alarms[k]<=BEFORE+12)).astype(int)
                    diff=fast('Residual')-fast(competitor)
                    spread=1.96*diff.std(ddof=1)/np.sqrt(N)
                    comparisons.append([rho,change,competitor,diff.mean(),diff.mean()-spread,diff.mean()+spread])
    save('performance','rho change method shifts pre_alarm later_alarm none any_alarm timely timely_if_active capped_delay_if_active',results)
    save('paired','rho change comparator incremental_timely low95 high95',comparisons)
    def group(rho,delta,field):
        return np.array([r[field] for r in results if r[0]==rho and r[1]==delta])
    false=group(FIT,0,7)
    assert max(abs(false[1:]-.05))<.016 and false[0]>.2
    x=series(38200,FIT,1)
    x[BEFORE+1:]+=1
    save('trace','sample reading raw_cusum residual_cusum',
         zip(range(1,STEPS+1),x[1:,0],score(x,'Raw')[:,0],score(x,'Residual')[:,0]))
    fig,l,r=canvas('38    /    Process monitoring','A control limit has to match the production line',
                   'Each shift contains 96 readings. The target is a 5% chance of at least one false signal per stable shift.')
    colors=[RUST,INK,TEAL,GRAY]
    bars=l.barh(methods,100*false,color=colors,height=.55)
    l.bar_label(bars,fmt='%.1f%%',padding=5,color=INK)
    l.set_xlim(0, min(110,max(false)*120))
    l.axvline(5,color=GRAY,ls='--')
    l.set_title('False alarms at correlation 0.72',color=INK,loc='left',weight='bold')
    for idx in (1,2,3):
        y=[100*group(FIT,d,8)[idx] for d in (.5,1.,1.5)]
        r.plot([.5,1.,1.5],y,'o-',lw=2.3,color=colors[idx],label=methods[idx])
    r.set(xticks=[.5,1.,1.5],xlabel='Sustained shift in marginal standard deviations',ylim=(0,42))
    r.set_title('Alarm within 12 readings, % of shifts',color=INK,loc='left',weight='bold')
    r.legend(frameon=False)
    finish(fig,'The IID limit assumes independent readings. The other three limits use the same correlation during calibration.',
           'Each comparison uses 6,000 fresh shifts. A signal before the change counts as a missed opportunity in the right panel.')
    print(false,group(FIT,1,8),group(.9,0,7), comparisons[8:10])


if __name__=='__main__':
    main()
