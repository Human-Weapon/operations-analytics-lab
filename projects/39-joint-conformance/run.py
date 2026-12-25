"""Choose a lower-cost setting under two simultaneous specifications."""
from scipy.stats import beta, t
import csv
from fractions import Fraction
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


def design(z):
    x,y=z.T
    return np.column_stack([np.ones(len(x)),x,y,x*y,x*x,y*y])


def exact_surfaces(X, obs):
    """Solve this small integer design exactly, using the six-decimal observations."""
    fixed = np.rint(obs * 1_000_000).astype(np.int64)
    A = X.astype(np.int64)
    assert np.array_equal(X, A) and np.array_equal(fixed / 1_000_000, obs)
    # With six columns and these bounded inputs both cross-products fit in int64.
    data = np.column_stack([A.T @ A, A.T @ fixed])
    rows = [list(map(Fraction, row)) for row in data.tolist()]
    for i, row in enumerate(rows):
        pivot = row[i]
        assert pivot  # The Gram matrix is positive definite for this design.
        rows[i] = [v / pivot for v in row]
        for j, other in enumerate(rows):
            if j != i:
                rows[j] = [v - other[i] * basis for v, basis in zip(other, rows[i])]
    return np.array([[v / 1_000_000 for v in row[len(rows):]] for row in rows], dtype=object)


def report_values(values):
    """Round in rational arithmetic before converting to the CSV representation."""
    return np.array([[float(round(v, 8)) for v in row] for row in values])


def line(z, rng, drift=False):
    # Latent physical functions are used only to make data and test frozen settings.
    x,y=z.T
    strength=54+3*x+2*y-1.25*x*y-1.35*x*x-.9*y*y
    ripple=6.6-1.2*x+1.25*y+.7*x*y+.65*x*x+.8*y*y
    error=rng.multivariate_normal([0,0],[[.64,.18],[.18,.36]],size=len(x))
    obs=np.column_stack([strength,ripple])+error
    if drift:
        obs += [-.8,.55]
    return obs


def lower(count,n):
    return beta.ppf(.05,count,n-count+1) if count else 0.


def main():
    # Five replicates of eight factorial/axial points plus ten center repetitions.
    rng=np.random.default_rng(39101)
    corners=[(a,b) for a in (-1,0,1) for b in (-1,0,1) if a or b]
    train=np.array(corners*5+[(0,0)]*10)
    rng.shuffle(train)
    obs=line(train,rng).round(6)
    save('design','run heat pressure strength ripple',[[i+1,*p,*r] for i,(p,r) in enumerate(zip(train,obs))])
    X=design(train)
    numerical,_,rank,_=np.linalg.lstsq(X,obs,rcond=None)
    rational=exact_surfaces(X,obs)
    coef=rational.astype(float)
    assert np.allclose(coef,numerical,rtol=0,atol=1e-11)
    df=len(train)-rank
    residuals=obs-X@coef
    sigma=np.sqrt(np.sum(residuals**2,axis=0)/df)
    assert rank==6 and np.allclose(X.T@residuals,0)
    save('fit','term strength ripple',[[term,*b] for term,b in zip(['constant','heat','pressure','cross','heat2','pressure2'],report_values(rational))])
    axis=np.arange(-20,21)/20
    scale=range(-20,21)
    ticks=np.array([(x,y) for x in scale for y in scale])
    grid=ticks/20
    G=design(grid)
    # Each basis row is an integer vector divided by 400. Several fitted
    # means lie exactly halfway between adjacent eight-decimal report values.
    x_tick,y_tick=ticks.T
    basis=np.column_stack([np.full(len(ticks),400),20*x_tick,20*y_tick,
                           x_tick*y_tick,x_tick**2,y_tick**2])
    fractions=basis.astype(object) @ rational / 400
    means=fractions.astype(float)
    assert np.allclose(means,G@numerical,rtol=0,atol=1e-11)
    printed=report_values(fractions)
    leverage=np.sum(G*np.linalg.solve(X.T@X,G.T).T,axis=1)
    predicted=np.sqrt(1+leverage[:,None])*sigma
    # Bonferroni splits 5% between strength below 52 and ripple above 8.
    buffer=t.ppf(.975,df)*predicted
    margins=np.column_stack([means[:,0]-52,8-means[:,1]])
    cost=np.rint((80000+440*ticks[:,0]+260*ticks[:,1]+3*ticks[:,0]**2)/8).astype(int)
    feasible=(margins>=0).all(axis=1)
    guarded=(margins>=buffer).all(axis=1)
    assert np.all(~guarded | feasible) and guarded.any()
    save('grid','heat pressure cents strength_fit ripple_fit lower_strength upper_ripple nominal guarded',
         [[*p,c,*out,m[0]-b[0],m[1]+b[1],int(v),int(g)] for p,c,out,m,b,v,g in
          zip(grid,cost,printed,means,buffer,feasible,guarded)])
    choices=[]
    for label,mask in [('Mean',feasible),('Joint',guarded)]:
        idx=min(np.where(mask)[0],key=lambda i:(cost[i],i))
        assert all(cost[idx]<=cost[i] for i in np.where(mask)[0])
        choices.append((label,idx))
    choices.append(('Current',int(np.argmin(np.linalg.norm(grid-[.65,-.15],axis=1)))))
    report=[]
    for env,seed in [('Stable',39102),('Shifted',39103)]:
        for label,idx in choices:
            # Common errors across candidate settings, independent of the design runs.
            n=2500
            y=line(np.tile(grid[idx],(n,1)),np.random.default_rng(seed),env=='Shifted')
            weak=y[:,0]<52
            high=y[:,1]>8
            both=(weak&high).sum()
            good=int((~(weak|high)).sum())
            assert good==n-weak.sum()-high.sum()+both
            bound=lower(good,n)
            report.append([env,label,*grid[idx],cost[idx],n,weak.sum(),high.sum(),both,good,good/n,bound,int(bound>=.95)])
    save('confirmation','condition policy heat pressure cents runs weak high_ripple both good yield_rate lower95 passes_gate',report)
    save('diagnostics','df strength_sd ripple_sd residual_correlation mean_candidates guarded_candidates',
         [[df,*sigma,np.corrcoef(residuals.T)[0,1],int(feasible.sum()),int(guarded.sum())]])
    fig,a,b=canvas('39    /    Response surfaces','What is the cheapest setting that passes both tests?',
                   'Fifty randomized trials inform the search. Independent runs check strength and surface ripple together.')
    a.contourf(axis,axis,(feasible.astype(int)+guarded.astype(int)).reshape(41,41).T,
               levels=[-.5,.5,1.5,2.5],colors=['#e8edef','#f8d5b5','#9adbc9'])
    colors=[RUST,TEAL,INK]
    for (name,i),c in zip(choices,colors):
        a.scatter(*grid[i],color=c,s=60,label=name,edgecolors='white',lw=1)
    a.set(xlabel="Heat setting",ylabel="Pressure setting")
    a.legend(frameon=True,ncol=3,loc='lower left',fontsize=9)
    a.set_title('Orange meets means, teal adds margins',loc='left',color=INK,weight='bold',size=11)
    for j,row in enumerate(report[:3]):
        b.plot([j-.07,j+.07],[100*row[-2],100*report[j+3][-2]],color=colors[j],lw=2)
        b.scatter(j-.07,100*row[-2],s=65,color=colors[j],label="Stable" if not j else None)
        b.scatter(j+.07,100*report[j+3][-2],marker='x',s=85,color=colors[j],label="Shifted" if not j else None)
    b.axhline(95,color=GRAY,ls='--')
    b.set(xlim=(-.3,2.3),xticks=[0,1,2],xticklabels=[x[0] for x in choices],ylim=(0,105))
    b.set_title('Lower 95% bound on joint yield, %',loc='left',color=INK,weight='bold',size=11)
    b.legend(loc='lower right',frameon=False)
    finish(fig,'Circles and crosses show the same settings before and after a change in incoming material.',
           'The dashed line marks the 95% release gate. The search margins apply pointwise. Confirmation uses 2,500 new trials per setting and condition.')
    print([(r[0],r[1],*r[2:5],r[-4],round(r[-2],4)) for r in report])


if __name__=='__main__':
    main()
