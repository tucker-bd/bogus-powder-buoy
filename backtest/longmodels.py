"""How far ahead do the models beat 'normal for this time of year'? NOAA GEFS ensemble average, winters 2020-21 to 2025-26, graded on the station.
Fixed before looking: water the ensemble average puts in the window -> chance of 6 in within any 24 hours of the window. Each winter graded with a rule fit on the other winters."""
import json, sys, numpy as np, pandas as pd
import backtest as B
rng = np.random.default_rng(11); YR = range(2020, 2026)
def logit(X, y, it=30):
    X = np.c_[np.ones(len(X)), X]; w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w)); w += np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X + 1e-2 * np.eye(len(w)), X.T @ (y - p))
    return w
use = lambda w, X: 1 / (1 + np.exp(-np.c_[np.ones(len(X)), X] @ w))
hr = pd.Series(B.hourly()).sort_index(); hr = hr.reindex(pd.date_range(hr.index[0], hr.index[-1], freq="h")); rows = []
for y in YR:
    g = json.loads((B.D / f"gefs_{y}.json").read_text()); j = g["points"].index(B.STATION)
    for run, st in g["runs"].items():
        r = pd.Timestamp(run); s = {int(h): v[j] / 25.4 for h, v in st.items() if v}
        def water(a, b):          # days a..b-1 after the run date, midnight to midnight Pacific Standard
            lo, hi = a * 24 + 8, b * 24 + 8; return sum(v * max(0, min(h, hi) - max(h - 6, lo)) / 6 for h, v in s.items())
        for a, b in [(0, 3), (3, 10), (10, 16)] + [(n, n + 1) for n in range(1, 15)]:
            t = hr[r + pd.Timedelta(days=a + (1 if b - a > 1 else 0)):r + pd.Timedelta(days=b)]
            if len(t) and t.notna().mean() > .75: rows.append((y, r, a, b, water(a, b), float(t.max() >= 6)))
R = pd.DataFrame(rows, columns="y r a b w hit".split()); print(f"station {B.STATION}")
out = {}
for (a, b), t in R.groupby(["a", "b"]):
    t = t.reset_index(drop=True); X = np.sqrt(t[["w"]].values); y = t.hit.values; p, c = np.zeros(len(t)), np.zeros(len(t))
    for q in YR: i = (t.y == q).values; p[i] = use(logit(X[~i], y[~i]), X[i]); c[i] = y[~i].mean()
    e, b0 = (c - y) ** 2 - (p - y) ** 2, (c - y) ** 2; J = [np.concatenate([np.flatnonzero(t.y == q) for q in rng.choice(YR, 6)]) for _ in range(800)]; bs = [e[k].sum() / b0[k].sum() for k in J]
    r = pd.Series(p).rank().values; n = y.sum(); auc = (r[y > 0].sum() - n * (n + 1) / 2) / (n * (len(y) - n)); w = logit(X, y); cut = np.quantile(p, [1 / 3, 2 / 3])
    nm = f"days {a}-{b - 1}" if b - a > 1 else f"day {a}"
    print(f"  {nm:11s} n {len(t)} normal {y.mean():.0%}  ranking score {auc:.2f}  error cut {e.sum() / b0.sum():+.1%} (95% {np.percentile(bs, 2.5):+.1%} to {np.percentile(bs, 97.5):+.1%})  driest/middle/wettest third {y[p <= cut[0]].mean():.0%} {y[(p > cut[0]) & (p <= cut[1])].mean():.0%} {y[p > cut[1]].mean():.0%}  said by the wettest third {p[p > cut[1]].mean():.0%}, range of odds {p.min():.0%}-{p.max():.0%}  rule {w.round(2).tolist()} sd {e.std():.2f}")
