"""Paired whole plots, randomized subplots and an exact test under the sharp null."""
from itertools import product
from scipy.stats import t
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


def simulate(rng, size, effect):
    # Each day flips one coin to allocate two batches to standard and warm.
    swap = rng.integers(2, size=(size, 12, 1, 1, 1))
    base = rng.normal(55, .7, (size, 12, 1, 1, 1))
    batch = rng.normal(0, 1.25, (size, 12, 2, 1, 1))
    strip = rng.normal(0, .35, (size, 12, 2, 2, 1))
    error = rng.normal(0, .48, (size, 12, 2, 2, 8))
    # Reorder each pair into standard, warm after physical allocation.
    pred = base + batch + strip + error
    y = np.where(swap, pred[:, :, ::-1], pred)
    y[:, :, 1] += effect
    y[:, :, :, 1] -= 1.15
    return y, swap


def contrasts(data):
    m = data.mean(axis=-1)
    delta = m[:, :, 1] - m[:, :, 0]
    return np.column_stack([(m[:, 1] - m[:, 0]).mean(axis=1),
                            delta.mean(axis=1), delta[:, 1] - delta[:, 0]])


def interval(x):
    se = x.std(ddof=1) / np.sqrt(len(x))
    half = t.ppf(.975, len(x) - 1) * se
    return [x.mean(), se, x.mean()-half, x.mean()+half, 2*t.sf(abs(x.mean()/se), len(x)-1)]


def naive(z):
    # Deliberately incorrect unit of replication, for comparison only.
    x = z.transpose(0, 2, 1, 3, 4).reshape(len(z), 2, -1)
    diff = x[:, 1].mean(axis=1) - x[:, 0].mean(axis=1)
    var = x.var(axis=2, ddof=1) / x.shape[2]
    se = np.sqrt(var.sum(axis=1))
    df = se**4 / (var**2).sum(axis=1) * (x.shape[2]-1)
    half = t.ppf(.975, df) * se
    return np.stack([diff, se, diff-half, diff+half, 2*t.sf(abs(diff/se), df)], axis=1)


def main():
    rng = np.random.default_rng(36177)
    obs, swap = simulate(rng, 1, .68)
    data = obs[0].round(5)
    runs = []
    for d, batch in product(range(12), range(2)):
        order = rng.permutation(2)
        for i, fast in enumerate(order):
            for r, y in enumerate(data[d, batch, fast]):
                runs.append([d+1, 1+(batch ^ int(swap[0,d,0,0,0])), batch, i+1, fast, r+1, y])
    save('readings', 'day physical_batch warm strip_order fast position peel_index', sorted(runs))
    x = contrasts(data)
    save('paired', 'day warm fast interaction', [[i+1, *r] for i, r in enumerate(x)])
    rows = [[name, *interval(col)] for name, col in zip(['Warm','Fast','Interaction'], x.T)]
    rows.append(['Naive', *naive(data[None])[0]])
    save('estimates', 'effect difference se lower95 upper95 p_two_sided', rows)
    minimum = .50
    stat = (rows[0][1]-minimum)/rows[0][2]
    save('threshold','minimum_gain t_stat df p_greater',[[minimum,stat,11,t.sf(stat,11)]])
    signs = np.array(list(product((-1, 1), repeat=12)))
    rand = np.abs(signs @ x[:, 0])
    count = int((rand >= abs(x[:, 0].sum())-1e-10).sum())
    assert count % 2 == 0 and 2 <= count <= 4096
    assert np.isclose(rows[0][1], rows[-1][1])
    assert np.allclose(contrasts(np.repeat(data, 3, axis=3)), x)
    assert np.allclose(contrasts(data[:, ::-1]), x * [-1, 1, -1])
    assert np.isclose(x[:, 0].mean(), data[:, 1].mean()-data[:, 0].mean())
    save('permutation', 'assignments as_extreme p_exact', [[len(rand), count, count/len(rand)]])
    # Independent experiments with no oven effect, maintaining the same dependence.
    sims = []
    truth = np.random.default_rng(36178)
    for _ in range(10):
        null, _ = simulate(truth, 400, 0)
        delta = (null[:, :, 1]-null[:, :, 0]).mean(axis=(2, 3))
        paired = abs(delta.mean(axis=1)) > t.ppf(.975, 11)*delta.std(axis=1,ddof=1)/np.sqrt(12)
        sims.extend(zip(paired, naive(null)[:, -1] < .05))
    rates = np.mean(sims, axis=0)
    assert .03 < rates[0] < .07 and rates[1] > rates[0]*3
    save('null_trials', 'method trials false_calls rate mc_se',
         [[name, len(sims), round(p*len(sims)), p, np.sqrt(p*(1-p)/len(sims))]
          for name, p in zip(['Paired','Naive'], rates)])
    fig, a, b = canvas("36    /    Experimental design", "An oven setting is a batch decision",
                       "Twelve days, two batches per day and 384 measurements of label adhesion.")
    for i, (row, c) in enumerate(zip([rows[-1],rows[0]],[RUST,TEAL])):
        a.errorbar(row[1],i,xerr=row[1]-row[3],fmt='o',color=c,capsize=6,lw=3)
        a.text(row[1],i+.18, f"{row[1]:+.2f}   [{row[3]:+.2f}, {row[4]:+.2f}]",ha='center',color=c,weight='bold')
    a.axvline(0, color=GRAY,ls='--')
    a.set(yticks=[0,1],yticklabels=["Naive","Paired"],ylim=(-.4,1.6),xlabel="Warm minus standard, index points")
    a.set_title("Estimated effect and 95% interval",loc='left',weight='bold',color=INK)
    bars = b.barh(['Naive','Paired'], 100*rates[::-1],color=[RUST,TEAL],height=.42)
    b.bar_label(bars,fmt='%.2f%%', padding=5,color=INK)
    b.set(xlim=(0,100),xlabel="False positive rate, %")
    b.axvline(5,ls='--',lw=1,color=GRAY)
    b.set_title("4,000 repeats with no oven effect",loc='left',weight='bold',color=INK)
    finish(fig, "Taking more readings on the same strip cannot create more independent oven assignments.",
           f"Exact two-sided test of the sharp oven null across 4,096 allocations, p = {count/4096:.3f}.  Dashed line on the right marks 5%.")
    print(rows, count, rates)


if __name__ == "__main__":
    main()
