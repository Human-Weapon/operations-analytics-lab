"""Censored life data and a check on extrapolation beyond the test bench."""
from scipy.special import logsumexp
from scipy.stats import beta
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

HORIZON = 700
FORMS = {"Linear": lambda x:x, "Log":np.log1p}


def sample(level,n,limit,rng):
    eta=4200*(1+level)**-1.18
    hours=eta*rng.weibull(2.3,n)
    return np.column_stack([np.repeat(level,n),np.minimum(hours,limit).round(5),hours<=limit])


def score(k,b,z,v,flag):
    # Profile out the intercept analytically. b is minus shape times the scale slope.
    raw=k*v+b*z
    d=flag.sum()
    norm=logsumexp(raw)
    loss=d*(norm-np.log(d)-np.log(k)+1) - flag@(raw-v)
    w=np.exp(raw-norm)
    features=np.column_stack([v,z])
    means=w@features
    grad=d*means-flag@features-[d/k,0]
    hess=d*((features-means).T*w)@(features-means)
    hess[0,0]+=d/k**2
    return loss,grad,hess,(norm-np.log(d))/k


def fit(data,form):
    z=FORMS[form](data[:,0])
    v=np.log(data[:,1])
    flag=data[:,2]
    theta=np.array([1.5,1.])
    assert flag.sum()>2 and np.ptp(z)>0
    for _ in range(45):
        loss,grad,hess,_=score(*theta,z,v,flag)
        if np.max(abs(grad))<1e-6:
            break
        step=np.linalg.solve(hess,grad)
        fraction=1.
        while fraction>1e-9:
            test=theta-fraction*step
            if test[0]>0 and score(*test,z,v,flag)[0]<=loss-1e-4*fraction*(grad@step)+1e-10:
                break
            fraction/=2
        theta-=step*fraction
    loss,grad,hess,a=score(*theta,z,v,flag)
    assert np.max(abs(grad))<1e-5 and np.min(np.linalg.eigvalsh(hess))>0
    k,b=theta
    logscale=a-b*z/k
    # Independent evaluation of log f and log S on the original time scale.
    u=k*(v-logscale)
    full=np.exp(u).sum()-flag@(np.log(k)-v+u)
    assert np.isclose(full,loss,rtol=0,atol=1e-7)
    assert abs(np.exp(u).sum()-flag.sum())<1e-6
    return k,a,-b/k,loss


def fail(par,form,level):
    k,a,slope,_=par
    eta=np.exp(a+slope*FORMS[form](level))
    return -np.expm1(-(HORIZON/eta)**k)


def main():
    rng=np.random.default_rng(40023)
    groups=[sample(z,90,900,rng) for z in (1.,2.,3.)]
    bench=np.concatenate(groups)
    unseen=sample(.25,1100,HORIZON,np.random.default_rng(40024))
    save('tests','split stress hours observed',[[label,z,y,int(d)] for label,part in
         [('Fit',bench),('Challenge',unseen)] for z,y,d in part])
    results,curves,boots=[],[],[]
    predictions={}
    fits={name:fit(bench,name) for name in FORMS}
    # Resample within stress to preserve the design. Use identical draws for both laws.
    for repeat in range(250):
        draw=np.concatenate([g[rng.integers(len(g),size=len(g))] for g in groups])
        for name in FORMS:
            p=fit(draw,name)
            boots.append([repeat,name,fail(p,name,0.),fail(p,name,.25)])
    save('bootstrap','draw law use_risk challenge_risk',boots)
    count=int(unseen[:,2].sum())
    n=len(unseen)
    interval=[beta.ppf(.025,count,n-count+1),beta.ppf(.975,count+1,n-count)]
    save('challenge','stress units failures fraction lower95 upper95',[[.25,n,count,count/n,*interval]])
    for law,pars in fits.items():
        risks=np.array([r[2:] for r in boots if r[1]==law])
        ci=np.quantile(risks,[.025,.975],axis=0)
        pred=fail(pars,law,.25)
        risk=fail(pars,law,0.)
        lm=fit(bench[bench[:,2]==1],law)
        results.append([law,*pars,risk,*ci[:,0],pred,*ci[:,1],abs(count/n-pred),fail(lm,law,0.)])
        x=np.linspace(0,3,61)
        y=fail(pars,law,x)
        assert np.all(np.diff(y)>0)
        predictions[law]=y
        curves.extend([[law,z,v] for z,v in zip(x,y)])
    save('fits','law shape intercept slope nll use_risk lo_use hi_use holdout_prediction lo_holdout hi_holdout holdout_error complete_only_use',results)
    save('projection','law stress risk',curves)
    counts=[]
    for part in [*groups,unseen]:
        counts.append([part[0,0],len(part),int(part[:,2].sum()),int((part[:,1]<=HORIZON).sum() if part is not unseen else count)])
    save('counts','level units events events_by_700',counts)
    fig,l,r=canvas('40    /    Reliability engineering','How far can a lifetime test extrapolate?',
                   'Label rollers at three stress levels inform the model. A lower-stress challenge is held out of both fits.')
    for i,(name,c) in enumerate(zip(FORMS,[RUST,TEAL])):
        l.plot(x,100*predictions[name],color=c,lw=2.3,label=name)
        mid,low,high=results[i][5:8]
        r.errorbar(100*mid,i,xerr=np.array([[mid-low,high-mid]]).T*100,fmt='o',capsize=6,lw=2.5,color=c)
        r.text(100*mid,i+.17,f'{100*mid:.2f}%',ha='center',color=c,weight='bold')
    l.scatter([g[0] for g in counts],[100*g[3]/g[1] for g in counts],c=INK,label='Observed',zorder=5)
    l.axvspan(0,1,color=GRAY,alpha=.10)
    l.set_xlabel('Coded stress level')
    l.legend(loc='upper left',frameon=False)
    l.set_title('Failure by 700 hours, %',loc='left',weight='bold',color=INK)
    r.set(yticks=[0,1],yticklabels=['Linear','Log'],ylim=(-.55,1.55),xlabel='Failure probability at use, %')
    r.set_xlim(left=0)
    r.axvline(3,color=GRAY,ls='--')
    r.set_title('Use condition at level zero',loc='left',weight='bold',color=INK)
    finish(fig,'The dashed line marks a hypothetical 3% limit. The error bars quantify sampling error within each model.',
           'Shading marks extrapolation below the test range. Neither curve uses the observed challenge at 0.25 during fitting.')
    print(np.round(np.array([a[1:] for a in results]),6),counts,interval)


if __name__=='__main__':
    main()
