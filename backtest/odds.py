"""Turns the models' water into tested odds. One hill per run: STATION=978 python3 odds.py -> data/odds_978.json; then python3 odds.py join -> ../odds.json
Input: GEFS ensemble average, winters 2020-21 to 2025-26 (fetch_gefs.py), scaled to the station gauge. For each day, the most water in any 24 hours ending
that day -> chance of 3, 6 or 12 in of new snow in any 24 hours ending that day. One rule for all lead times, so it fades smoothly with distance.
Cap: bold calls past day 3 came true less often than they said, so odds there stop at how often the 50 boldest calls at that range (three hills together) came true.
That was decided after seeing these same winters, so it is a cautious fix, not an independently tested one. Days 0-3 stop at the highest odds given in testing.
Every number printed is for a winter the rule was not fit on. Also writes each model's long-run gauge/model factor (models.py showed it beats the 90-day one)."""
import json, pathlib, sys
import numpy as np, pandas as pd
import backtest as B

ROOT = pathlib.Path(__file__).parent.parent
HILL = {"978": "Bogus", "370": "Brundage", "450": "Sun Valley", "365": "Bridger Bowl"}; POOL = ("978", "370", "450")          # POOL sets the limits on bold calls; Bridger Bowl was added later and uses the same ones
YR = list(range(2020, 2026)); LEV = (3, 6, 12); SPANS = ((0, 3), (3, 10), (10, 16))
rng = np.random.default_rng(13)

def logit(X, y, ridge=1e-2, it=40):
    X = np.c_[np.ones(len(X)), X]; w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-np.clip(X @ w, -30, 30)))
        w += np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X + ridge * np.eye(len(w)), X.T @ (y - p) - ridge * w)
    return w

def use(w, X): return 1 / (1 + np.exp(-(np.c_[np.ones(len(X)), X] @ w)))
def feat(x, k): return np.c_[np.sqrt(x), k / 10, np.sqrt(x) * k / 10]

def boot(e, b, y):
    y = np.asarray(y); s = []
    for _ in range(500):
        j = np.concatenate([np.flatnonzero(y == q) for q in rng.choice(YR, len(YR))]); s.append(e[j].sum() / b[j].sum())
    return f"{e.sum() / b.sum():+.1%} (95% {np.percentile(s, 2.5):+.1%} to {np.percentile(s, 97.5):+.1%})"

def cv(X, y, yr):
    """Odds for each row from a rule fit on the other winters, and those winters' plain average."""
    p, c = np.zeros(len(y)), np.zeros(len(y))
    for q in YR:
        i = yr == q; p[i] = use(logit(X[~i], y[~i]), X[i]); c[i] = y[~i].mean()
    return p, c

def main():
    st = B.STATION; hr = pd.Series(B.hourly()).sort_index(); hr = hr.reindex(pd.date_range(hr.index[0], hr.index[-1], freq="h"))
    d = json.loads((B.D / f"snotel_{st}.json").read_text())[0]["data"]
    g = next(pd.Series({v["date"]: v.get("value") for v in e["values"]}, dtype=float) for e in d if e["stationElement"]["elementCode"] == "PREC")
    g.index = pd.to_datetime(g.index); g = g.asfreq("D").diff(); g = g[(g >= 0) & (g < 8)]; day, span, bal = [], [], []
    for y in YR:
        J = json.loads((B.D / f"gefs_{y}.json").read_text()); j = J["points"].index(st)
        for run, s in J["runs"].items():
            r = pd.Timestamp(run); v = np.array([s[str(h)][j] / 25.4 for h in range(6, 385, 6)]); cum = np.r_[0, np.cumsum(v)]
            def at(h): return np.interp(h, np.arange(65) * 6, cum)          # water in the first h hours
            for k in range(3):
                q = r + pd.Timedelta(days=k)
                if q in g.index: bal.append((y, at(24 * k + 32) - at(24 * k + 8), g[q]))
            for k in range(15):
                e = [24 * k + 8 + 6 * n for n in range(1, 5)]; t = hr[r + pd.Timedelta(days=k):r + pd.Timedelta(days=k + 1)]
                if t.notna().mean() > .75: day.append((y, k, max(at(x) - at(max(0, x - 24)) for x in e), t.max()))
            for n, (a, b) in enumerate(SPANS):
                t = hr[r + pd.Timedelta(days=a + 1):r + pd.Timedelta(days=b)]
                if t.notna().mean() > .75: span.append((y, n, at(min(384, 24 * b + 8)) - at(24 * a + 8), t.max()))
    bal = np.array(bal); fac = bal[:, 2].sum() / bal[:, 1].sum()
    T = pd.DataFrame(day, columns=["y", "k", "x", "m"]); S = pd.DataFrame(span, columns=["y", "n", "x", "m"]); T.x *= fac; S.x *= fac
    wet = {"gfs05": round(fac, 2)}
    for m, f in (("ecmwf_ifs025", "ecmwf_ifs025"), ("gem_global", "cmc_gem_gdps"), ("ecmwf_aifs025", "ecmwf_aifs025_single")):
        q = pd.Series(json.loads((B.D / f"stitched_{f}.json").read_text())[st]); q.index = pd.to_datetime(q.index)
        z = pd.DataFrame({"f": q, "o": g}).dropna(); z = z[z.index.month.isin([11, 12, 1, 2, 3, 4])]; wet[m] = round(z.o.sum() / z.f.sum(), 2)
    print(f"== {HILL[st]}: GEFS gauge/model by winter " + " ".join(f"{y}: {bal[bal[:, 0] == y][:, 2].sum() / bal[bal[:, 0] == y][:, 1].sum():.2f}" for y in YR) + f"; factors used {wet}")
    out = {"wet": wet, "day": {}, "span": [], "cap": {}}
    for L in LEV:
        y = (T.m >= L).astype(float).values; X = feat(T.x.values, T.k.values); p, c = cv(X, y, T.y.values)
        e, b = (c - y) ** 2 - (p - y) ** 2, (c - y) ** 2; out["day"][str(L)] = [round(float(v), 4) for v in logit(X, y)]
        print(f" {L} in: normal day {y.mean():.1%}")
        for a, z in ((0, 0), (1, 3), (4, 6), (7, 9), (10, 12), (13, 14)):
            i = ((T.k >= a) & (T.k <= z)).values; print(f"   days {a}-{z}: error cut {boot(e[i], b[i], T.y[i])}  highest odds given {p[i].max():.0%}")
        out["cap"][str(L)] = [round(float(p[((T.k >= a) & (T.k <= z)).values].max()), 2) for a, z in ((0, 0), (1, 3), (4, 6), (7, 9), (10, 12), (13, 14)) for _ in range(a, z + 1)]
        if L == 6:
            for a, z in ((0, 9), (10, 14)):
                i = ((T.k >= a) & (T.k <= z)).values; q = pd.DataFrame({"p": p[i], "y": y[i]})
                q = q.groupby(pd.cut(q.p, [0, .05, .1, .2, .35, .5, 1]), observed=True).agg(n=("y", "size"), said=("p", "mean"), happened=("y", "mean")).round(2)
                print(f"   when it said... (days {a}-{z})\n" + "\n".join("     " + x for x in q.to_string().splitlines()))
    for n, (a, z) in enumerate(SPANS):
        t = S[S.n == n]; y = (t.m >= 6).astype(float).values; X = np.sqrt(t.x.values)[:, None]; p, c = cv(X, y, t.y.values)
        print(f" 6 in at least once, days {a}-{z - 1}: normal {y.mean():.0%}, error cut {boot((c - y) ** 2 - (p - y) ** 2, (c - y) ** 2, t.y)}, odds given {p.min():.0%} to {p.max():.0%}")
        out["span"].append([round(float(v), 4) for v in logit(X, y)])
    for L in LEV: T[f"h{L}"] = (T.m >= L).astype(float); T[f"p{L}"] = cv(feat(T.x.values, T.k.values), T[f"h{L}"].values, T.y.values)[0]
    T.to_csv(B.D / f"odds_{st}.csv", index=False)
    (B.D / f"odds_{st}.json").write_text(json.dumps(out))

if __name__ == "__main__":
    if sys.argv[1:] == ["join"]:
        Q = pd.concat([pd.read_csv(B.D / f"odds_{s}.csv") for s in POOL]); print("All three hills together, 6 in, odds given on winters the rule had not seen (nearby days share storms, so these counts overstate the evidence)")
        for a, z in ((0, 3), (4, 6), (7, 9), (10, 14)):
            i = Q[(Q.k >= a) & (Q.k <= z)]; g = i.groupby(pd.cut(i.p6, [0, .1, .25, .4, .55, .7, 1]), observed=True).agg(n=("h6", "size"), said=("p6", "mean"), happened=("h6", "mean")).round(2); print(f"days {a}-{z}\n{g.to_string()}")
        O = {s: json.loads((B.D / f"odds_{s}.json").read_text()) for s in HILL}
        for L in LEV:
            for a, z in ((4, 6), (7, 9), (10, 14)):
                i = Q[(Q.k >= a) & (Q.k <= z)].nlargest(50, f"p{L}"); c = round(float(i[f"h{L}"].mean()), 2); print(f"{L} in, days {a}-{z}: 50 boldest calls said {i[f'p{L}'].mean():.0%}, happened {c:.0%} -> cap")
                for s in O: O[s]["cap"][str(L)][a:z + 1] = [c] * (z + 1 - a)
        (ROOT / "odds.json").write_text(json.dumps(O, indent=1) + "\n")
    else: main()
