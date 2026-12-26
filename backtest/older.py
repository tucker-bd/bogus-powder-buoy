"""Older winters (NOAA reforecasts, fetch_reforecast.py) against the page's 6 in rule, days 0-8. Set before any of it was run:
  A  hold up?     today's rule, fit on 2020-21 to 2025-26 only, graded on 2004-05 to 2019-20. The strong El Nino winters are shown on their own.
  B  more winters add the old winters when fitting, grade on the six recent ones (same model version as the page). Keep if: 95% range above zero, better in 4+ of 6 winters, no hill clearly worse.
  C  storm track  700 mb wind (southwest = up from northern California, west and northwest = in from Oregon and Washington) on top of water + temperature, all winters.
                  Keep if: 95% range above zero, better in 60%+ of winters, no hill clearly worse.
  D  Big Wood     south wind for Sun Valley alone, same marks as C.
STATION=978 python3 older.py for each hill, then python3 older.py join"""
import json, sys
import numpy as np, pandas as pd
import backtest as B
from better import feats, table
from odds import HILL, POOL, YR, logit, use
OLD = list(range(2004, 2020)); NINO = (2009, 2015, 2023); rng = np.random.default_rng(5)
def old():
    st = B.STATION; hr = pd.Series(B.hourly()).sort_index(); hr = hr.reindex(pd.date_range(hr.index[0], hr.index[-1], freq="h")); hh = np.arange(41) * 6; low = hh[:-1]
    d = json.loads((B.D / f"snotel_{st}.json").read_text())[0]["data"]; g = next(pd.Series({v["date"]: v.get("value") for v in e["values"]}, dtype=float) for e in d if e["stationElement"]["elementCode"] == "PREC")
    g.index = pd.to_datetime(g.index); g = g.asfreq("D").diff(); g = g[(g >= 0) & (g < 8)]; runs, bal = [], []
    for y in OLD:
        f = B.D / f"refor_{y}.json"
        if not f.exists(): continue
        J = json.loads(f.read_text()); j = J["points"].index(st)
        for run, s in J["runs"].items():
            r = pd.Timestamp(run); P = np.array([s[str(h)]["p"][j] for h in range(6, 241, 6)]) / 25.4; hu = np.arange(12, 241, 12)
            U = {n: np.interp(low + 6, hu, [s.get(str(h), {}).get(n, [np.nan] * 9)[j] for h in hu]) for n in "tuv"}; runs.append((y, r, P, U)); cum = np.r_[0, np.cumsum(P)]
            for k in range(3):
                q = r + pd.Timedelta(days=k)
                if q in g.index: bal.append((np.interp(24 * k + 32, hh, cum) - np.interp(24 * k + 8, hh, cum), g[q]))
    m, w = np.array(bal).sum(0); fac = w / m; rows = []
    for y, r, P, U in runs:
        P = P * fac; cum = np.r_[0, np.cumsum(P)]
        for k in range(9):
            t = hr[r + pd.Timedelta(days=k):r + pd.Timedelta(days=k + 1)]
            if not t.notna().mean() > .75: continue
            x, e = max((np.interp(z, hh, cum) - np.interp(max(0, z - 24), hh, cum), z) for z in (24 * k + 8 + 6 * n for n in range(1, 5)))
            q = np.clip(np.minimum(low + 6, e) - np.maximum(low, e - 24), 0, 6) / 6 * (P + .002); rows.append((y, k, max(x, 0), *((U[n] * q).sum() / q.sum() for n in "tuv"), t.max()))
    T = pd.DataFrame(rows, columns=["y", "k", "x", "t", "u", "v", "m"]); T["t"] = (T.t - 265.15) / 5; return T, fac, np.corrcoef(np.array(bal).T)[0, 1]
def main():
    N = table(); N = N[N.k <= 8]; O, fac, cor = old(); c = ["y", "k", "x", "t", "u", "v", "m"]; Q = pd.concat([N[c], O[c]]).dropna().reset_index(drop=True); y = (Q.m >= 6).astype(float).values; g = Q.y.values; new = np.isin(g, YR)
    X = feats(Q, "temperature"); Q["h"] = y; r = np.sqrt(Q.x.values); XW = np.column_stack([X, Q.u / 10, Q.v / 10, r * Q.u / 10, r * Q.v / 10]); XS = np.column_stack([X, r * Q.v / 10])
    for n in ("six", "all", "avg", "wind", "south"): Q[n] = np.nan
    wo = use(logit(X[new], y[new]), X)
    for q in np.unique(g):
        i = g == q; a = ~i & new; Q.loc[i, "six"] = use(logit(X[a], y[a]), X[i]) if new[i][0] else wo[i]; Q.loc[i, "avg"] = y[a].mean()
        for n, Z in (("all", X), ("wind", XW), ("south", XS)): Q.loc[i, n] = use(logit(Z[~i], y[~i]), Z[i])
    Q["hill"] = HILL[B.STATION]; Q.to_csv(B.D / f"older_{B.STATION}.csv", index=False); print(HILL[B.STATION], f"old forecasts {(~new).sum()}, water scaled {fac:.2f}x, matches the gauge {cor:.2f}")
def join():
    Q = pd.concat([pd.read_csv(B.D / f"older_{s}.csv") for s in POOL], ignore_index=True)
    def line(D, new, old):
        ys = np.unique(D.y); z = pd.DataFrame({"y": D.y, "e": (D[old] - D.h) ** 2 - (D[new] - D.h) ** 2, "b": (D.avg - D.h) ** 2}).groupby("y").sum(); e, b = z.e.values, z.b.values
        s = [e[j].sum() / b[j].sum() for j in (rng.choice(len(ys), len(ys)) for _ in range(3000))] if len(ys) > 3 else [np.nan]
        return f"{e.sum() / b.sum():+.1%}" + (f" (95% {np.percentile(s, 2.5):+.1%} to {np.percentile(s, 97.5):+.1%})" if len(ys) > 3 else "") + f", better in {(e > 0).sum()} of {len(ys)} winters"
    def each(D, new, old): return "".join(f"\n     {h:11s}{line(D[D.hill == h], new, old)}" for h in [HILL[s] for s in POOL])
    o, n = Q[Q.y < 2020], Q[Q.y >= 2020]; print("A  today's rule on winters it never saw, error cut against guessing the average\n   old winters", line(o, "six", "avg") + each(o, "six", "avg"), "\n   recent winters", line(n, "six", "avg"))
    for w in NINO: d = Q[Q.y == w]; print(f"   strong El Nino {w}-{(w + 1) % 100:02d}: {line(d, 'six', 'avg')}; said {d.six.mean():.1%}, happened {d.h.mean():.1%}" + "".join(f"; {h} {q.six.mean():.0%}/{q.h.mean():.0%}" for h, q in d.groupby("hill")))
    print("   said vs happened, old winters\n    ", o.groupby(pd.cut(o.six, [0, .1, .25, .4, .55, 1]), observed=True).agg(n=("h", "size"), said=("six", "mean"), happened=("h", "mean")).round(3).to_string().replace("\n", "\n     "))
    print("B  more winters", line(n, "all", "six") + each(n, "all", "six")); print("C  storm track, all winters", line(Q, "wind", "all") + each(Q, "wind", "all"), "\n   recent winters only", line(n, "wind", "all"))
    print("D  Big Wood, Sun Valley", line(Q[Q.hill == "Sun Valley"], "south", "all"))
    d = (np.degrees(np.arctan2(-Q.u, -Q.v)) % 360); S = Q.assign(way=pd.cut(d, [0, 90, 160, 200, 225, 247.5, 270, 292.5, 360], labels=["N-E", "E-SSE", "S", "SSW-SW", "SW-WSW", "WSW-W", "W-WNW", "NW-N"], right=False)); S = S[(S.k <= 3) & (S.x >= .25)]
    print("   days 0-3, storm forecast, by wind:\n    ", S.groupby(["hill", "way"], observed=True).agg(n=("h", "size"), winters=("y", "nunique"), said=("all", "mean"), happened=("h", "mean")).round(2).to_string().replace("\n", "\n     "))
if __name__ == "__main__": join() if sys.argv[1:] == ["join"] else main()
