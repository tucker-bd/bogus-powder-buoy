"""Do Oregon/Washington buoys warn of Bogus powder 1-3 days ahead?
Fixed before looking: today's peak waves (and lowest pressure) at each buoy -> 6 in within any 24 hours of the NEXT 3 days (the 24 hours must start after today ends).
Buoys: 46005, 46002 (offshore), 46089, 46050, 46029 (near shore). Fit on winters before 2015-16, graded on winters after.
Coast waves = average of whichever of the five reported that day (at least two), each scaled by its own usual height and spread."""
import numpy as np, pandas as pd
import backtest as B
IDS = ["46005", "46002", "46089", "46050", "46029"]
rng = np.random.default_rng(5)

def pressure(b):
    out = []
    for f in sorted(B.D.glob(f"{b}_*")):
        t = pd.read_csv(f, sep=r"\s+", low_memory=False, dtype=str); t.columns = [c.lstrip("#") for c in t.columns]
        t = t[pd.to_numeric(t.iloc[:, 0], errors="coerce").notna()]
        c = "PRES" if "PRES" in t else "BAR"; y = t["YYYY"] if "YYYY" in t else t["YY"]
        i = pd.to_datetime(y + "-" + t["MM"] + "-" + t["DD"], errors="coerce")
        out.append(pd.Series(pd.to_numeric(t[c], errors="coerce").values, index=i))
    s = pd.concat(out); s = s[(s > 940) & (s < 1060)]; return s.groupby(level=0).min()

def auc(p, y):
    r = pd.Series(p).rank().values; n = y.sum(); return (r[y > 0].sum() - n * (n + 1) / 2) / (n * (len(y) - n))

def logit(X, y, it=30):
    X = np.c_[np.ones(len(X)), X]; w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w)); w += np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X + 1e-3 * np.eye(len(w)), X.T @ (y - p))
    return lambda Z: 1 / (1 + np.exp(-np.c_[np.ones(len(Z)), Z] @ w))

s = B.snow()
W = pd.DataFrame({b: B.buoy(b) for b in IDS}); P = pd.DataFrame({b: pressure(b) for b in IDS})
days = pd.DatetimeIndex([d for y in B.SEASONS for d in pd.date_range(f"{y}-11-01", periods=B.NDAY - 3)])
win = pd.Series([d.year if d.month > 8 else d.year - 1 for d in days], index=days)
new = s.new.reindex(pd.date_range(s.index[0], s.index[-1]))
hr = pd.Series(B.hourly()).sort_index(); hr = hr.reindex(pd.date_range(hr.index[0], hr.index[-1], freq="h"))
def ahead(k):
    """Most in any 24 hours lying wholly inside the k days after each day."""
    n = 24 * (k - 1) + 1; r = hr.rolling(n, min_periods=int(n * .75)).max()
    return pd.Series(r.reindex(days + pd.Timedelta(days=k + 1)).values, index=days)
fut = ahead(3)
tr = win < B.SPLIT
def scale(F):
    F = F.reindex(days); m, sd = F[tr].mean(), F[tr].std(); z = (F - m) / sd
    return z.mean(axis=1).where(z.notna().sum(axis=1) >= 2), m, sd
zw, m, sd = scale(W); zp, pm, ps = scale(P)
if __name__ == "__main__":
    print("usual peak ft\n", m.round(1).to_dict(), "\nspread\n", sd.round(1).to_dict())
    for in_ in (6, 3):
        y = (fut >= in_).astype(float).where(fut.notna()); k = zw.notna() & zp.notna() & y.notna(); a, b = k & tr, k & ~tr
        print(f"\n== {in_} in day within the next 1-3 days: normal {y[a].mean():.1%} older, {y[b].mean():.1%} newer; {int(a.sum())}/{int(b.sum())} days")
        for nm, X in {"waves": zw, "pressure": zp, "waves+pressure": pd.concat([zw, zp], axis=1)}.items():
            X = pd.DataFrame(X); f = logit(X[a].values, y[a].values); p = f(X[b].values); yb = y[b].values
            base = np.mean((y[a].mean() - yb) ** 2); wb = win[b].values; u = np.unique(wb); A = auc(p, yb)
            boot = []
            for _ in range(1000):
                j = np.concatenate([np.flatnonzero(wb == q) for q in rng.choice(u, len(u))]); boot.append(auc(p[j], yb[j]))
            print(f"  {nm:15s} graded on newer winters: ranking score {A:.3f} (0.5 = coin flip, 95% {np.percentile(boot,2.5):.2f}-{np.percentile(boot,97.5):.2f}), "
                  f"error cut vs normal {1 - np.mean((p - yb) ** 2) / base:+.1%}")
        print("  by coast-wave level (cuts from older winters)")
        cut = zw[a].quantile([.5, .8, .93]).tolist(); g = pd.cut(zw, [-9, *cut, 99], labels=["calm half", "50-80%", "80-93%", "top 7%"])
        print(pd.DataFrame({"older n": y[a].groupby(g[a], observed=False).size(), "older": y[a].groupby(g[a], observed=False).mean().round(3),
            "newer n": y[b].groupby(g[b], observed=False).size(), "newer": y[b].groupby(g[b], observed=False).mean().round(3)}).to_string(), "\n  cuts", np.round(cut, 2))
        for lag in (1, 2, 3):
            yl = (new.shift(-lag).reindex(days) >= in_).astype(float); hi = zw >= cut[1]
            print(f"  exactly {lag} day(s) later: high coast waves (top 20%) {yl[k & hi].mean():.1%} vs other days {yl[k & ~hi].mean():.1%}")
        for b_ in IDS:
            q = W[b_].reindex(days); c = q.notna() & y.notna(); print(f"  {b_} alone: ranking score older {auc(q[c&tr].values,y[c&tr].values):.3f} newer {auc(q[c&~tr].values,y[c&~tr].values):.3f}")

    # Weights for the live page: the older-winter fit, exactly as graded above.
    import json
    out = {"ids": IDS, "wave": {b: [round(m[b], 2), round(sd[b], 2)] for b in IDS}, "pres": {b: [round(pm[b], 1), round(ps[b], 2)] for b in IDS}}
    X = pd.concat([zw, zp], axis=1)
    print("\n== live rule, newer winters only ==")
    for in_ in (6, 3):
        y = (fut >= in_).astype(float).where(fut.notna()); k = X.notna().all(axis=1) & y.notna(); a, b = k & tr, k & ~tr
        f = logit(X[a].values, y[a].values); z0 = f(np.zeros((1, 2)))[0]; L = lambda q: np.log(q / (1 - q)); c0 = L(z0)
        out[f"w{in_}"] = [round(float(v), 4) for v in (c0, L(f(np.array([[1., 0]]))[0]) - c0, L(f(np.array([[0, 1.]]))[0]) - c0)]
        p = pd.Series(f(X[b].values), index=y[b].index); g = pd.cut(p, p.quantile([0, .25, .5, .75, .9, 1]).values, include_lowest=True)
        print(in_, "in\n", pd.DataFrame({"days": p.groupby(g, observed=False).size(), "said": p.groupby(g, observed=False).mean().round(3), "happened": y[b].groupby(g, observed=False).mean().round(3)}).to_string())
        out[f"normal{in_}"] = round(float(y[b].mean()), 3)
        if in_ == 6:
            q = p.quantile([.25, .9]).values; out["low"] = [round(float(q[0]), 3), round(float(y[b][p <= q[0]].mean()), 3)]; out["high"] = [round(float(q[1]), 3), round(float(y[b][p >= q[1]].mean()), 3)]
    (B.pathlib.Path(__file__).parent.parent / {"978": "coast_bogus.json", "370": "coast_brundage.json", "450": "coast_sunvalley.json", "365": "coast_bridger.json"}[B.STATION]).write_text(json.dumps(out, indent=1) + "\n"); print(out)
