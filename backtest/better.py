"""Can the tested odds be made better? Four ideas, set before looking, on GEFS every day of winters 2020-21 to 2025-26 (fetch_gefs_daily.py).
  more storms   same rule as odds.py, fit on every day instead of every third day
  temperature   700 mb (about 10,000 ft) temperature while the heaviest 24 hours fall
  agreement     how far apart NOAA's 31 runs are on the water in those 24 hours
  wind          700 mb wind direction and strength in those 24 hours
Each winter is graded with a rule fit on the other five. Keep an idea only if, for 6 in on days 0-9, it cuts error for the three hills together by more
than noise (95% range above zero, resampling whole winters) and no single hill gets worse.
One hill per run: STATION=978 python3 better.py ; then python3 better.py join"""
import json, sys
import numpy as np, pandas as pd
import backtest as B
from odds import HILL, LEV, YR, cv, logit, use

def table():
    st = B.STATION; hr = pd.Series(B.hourly()).sort_index(); hr = hr.reindex(pd.date_range(hr.index[0], hr.index[-1], freq="h"))
    fac = json.loads((B.D / f"odds_{st}.json").read_text())["wet"]["gfs05"]; rows = []
    for y in YR:
        J = json.loads((B.D / f"gefsd_{y}.json").read_text()); j = J["points"].index(st)
        for run, s in J["runs"].items():
            r = pd.Timestamp(run); third = (r - pd.Timestamp(y, 11, 1)).days % 3 == 0
            A = {n: np.array([(s.get(str(h)) or {}).get(n, [np.nan] * 9)[j] for h in range(6, 385, 6)], float) for n in ("p", "ps", "t", "u", "v")}
            if np.isnan(A["p"]).any(): continue
            P = A["p"] / 25.4 * fac; S = A["ps"] / 25.4 * fac; cum = np.r_[0, np.cumsum(P)]; hh = np.arange(65) * 6; low = np.arange(64) * 6
            for k in range(15):
                t = hr[r + pd.Timedelta(days=k):r + pd.Timedelta(days=k + 1)]
                if not t.notna().mean() > .75: continue
                x, e = max((np.interp(z, hh, cum) - np.interp(max(0, z - 24), hh, cum), z) for z in (24 * k + 8 + 6 * n for n in range(1, 5)))
                w = np.clip(np.minimum(low + 6, e) - np.maximum(low, e - 24), 0, 6) / 6; i = w > 0; q = w[i] * (P[i] + .002)      # weight by when the water falls
                rows.append((y, third, k, max(x, 0), (S[i] * w[i]).sum(), *((A[n][i] * q).sum() / q.sum() for n in "tuv"), t.max()))
    T = pd.DataFrame(rows, columns=["y", "third", "k", "x", "s", "t", "u", "v", "m"]); T["t"] = (T.t - 265.15) / 5; return T      # 0 = -8 C, 1 = 5 C warmer

def feats(T, name):
    q = np.sqrt(T.x.values); k = T.k.values / 10; F = [q, k, q * k]
    if name in ("temperature", "all"): F += [T.t, T.t ** 2, q * T.t, q * T.t ** 2]
    if name in ("agreement", "all"): F += [np.sqrt(T.s), np.sqrt(T.s) * k]
    if name in ("wind", "all"): F += [T.u / 10, T.v / 10, q * T.u / 10, q * T.v / 10]
    return np.column_stack(F)

NAMES = ("base", "temperature", "agreement", "wind", "all")
def main():
    T = table(); near = T.k <= 9
    for L in LEV:
        T[f"h{L}"] = y = (T.m >= L).astype(float); X = feats(T, "base"); p = np.zeros(len(T))
        for q in YR: i = (T.y == q).values; tr = ~i & T.third.values; p[i] = use(logit(X[tr], y.values[tr]), X[i])
        T[f"now{L}"] = p; T[f"base{L}"], T[f"avg{L}"] = cv(X, y.values, T.y.values)
        N = T[near & T[["s", "t", "u", "v"]].notna().all(axis=1)]
        for n in NAMES[1:]: T.loc[N.index, f"{n}{L}"] = cv(feats(N, n), N[f"h{L}"].values, N.y.values)[0]
    T.to_csv(B.D / f"better_{B.STATION}.csv", index=False); print(B.STATION, len(T), "forecasts,", int(near.sum()), "of them days 0-9, with upper air", len(N))

def join():
    Q = pd.concat([pd.read_csv(B.D / f"better_{s}.csv").assign(hill=n) for s, n in HILL.items()], ignore_index=True); rng = np.random.default_rng(17)
    draw = [rng.choice(len(YR), len(YR)) for _ in range(2000)]
    def line(D, L, new, old):
        D = D[D[f"{new}{L}"].notna()]; g = pd.DataFrame({"y": D.y, "e": (D[f"{old}{L}"] - D[f"h{L}"]) ** 2 - (D[f"{new}{L}"] - D[f"h{L}"]) ** 2, "b": (D[f"avg{L}"] - D[f"h{L}"]) ** 2}).groupby("y").sum().reindex(YR)
        e, b = g.e.values, g.b.values; s = [e[j].sum() / b[j].sum() for j in draw]
        return f"{e.sum() / b.sum():+.1%} (95% {np.percentile(s, 2.5):+.1%} to {np.percentile(s, 97.5):+.1%}), better in {(e > 0).sum()} of 6 winters"
    near = Q[Q.k <= 9]; print("Extra error cut, on top of the rule before it. 1% here = 1% of the error you get from always guessing the winter average.")
    for new, old, nm in (("base", "now", "more storms (against today's rule)"), ("temperature", "base", "temperature"), ("agreement", "base", "agreement"), ("wind", "base", "wind"), ("all", "base", "all three together"), ("all", "now", "everything, against today's rule")):
        print(f"\n== {nm}\n  6 in, days 0-9, three hills: {line(near, 6, new, old)}   <- the test")
        for h in HILL.values(): print(f"     {h:11s} {line(near[near.hill == h], 6, new, old)}")
        for a, z in ((0, 0), (1, 3), (4, 6), (7, 9)): print(f"     days {a}-{z}    {line(near[(near.k >= a) & (near.k <= z)], 6, new, old)}")
        print(f"  3 in  {line(near, 3, new, old)}\n  12 in {line(near, 12, new, old)}")
        if new == "base": print(f"  6 in, days 10-14 {line(Q[Q.k >= 10], 6, new, old)}")
    print("\n== said vs happened, 6 in, days 0-9")
    for n in ("now", "base", "all"):
        D = near[near[f"{n}6"].notna()]; g = D.groupby(pd.cut(D[f"{n}6"], [0, .1, .25, .4, .55, .7, 1]), observed=True).agg(n=("h6", "size"), said=(f"{n}6", "mean"), happened=("h6", "mean")).round(2); print(n, "\n" + g.to_string())

if __name__ == "__main__": join() if sys.argv[1:] == ["join"] else main()
