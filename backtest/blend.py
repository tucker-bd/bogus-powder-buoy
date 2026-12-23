"""Does blending models beat NOAA's ensemble average alone? Past forecasts since January 2024 (fetch_previous.py, fetch_gefs_daily.py). Set before looking:
  Same days, 1 to 7 days ahead, three hills. Input = most water in any 24 hours ending that day, scaled to the station gauge with the other winters.
  The blend is GFS + ECMWF + GEM, equal shares, each model's single main run (the page uses their ensembles; those aren't archived). AIFS is added where it exists.
  NOAA's average comes from a run about 10 hours fresher than the others, so the blend has to win from behind. GFS's single run is shown too, as the like-for-like rival.
  Every input gets the same NOAA temperature and the same kind of rule, fit on the other winters. "Winters": spring 2024, 2024-25, 2025-26, fall 2026.
  Pass: for 6 in, error cut with a 95% range (resampling weeks) above zero, no hill clearly worse. Then check today's live rule with the blend as input: said vs happened."""
import json, os, sys
import numpy as np, pandas as pd
import backtest as B, snow24
from better import feats
from odds import HILL, ROOT, logit, use
M = {"gfs": "gfs_seamless", "ecmwf": "ecmwf_ifs025", "gem": "gem_seamless", "aifs": "ecmwf_aifs025_single"}; rng = np.random.default_rng(23); WIN = lambda d: d.dt.year - (d.dt.month < 8)
def build(st):
    now = snow24.gains(json.loads((B.D / f"{B.HOURLY}2026.json").read_text())[0]["data"], json.loads((B.D / f"snotel_{st}.json").read_text())[0]["data"])      # this fall, not in B.SEASONS yet
    hr = pd.Series({**B.hourly(), **now}).sort_index(); hr = hr.reindex(pd.date_range(hr.index[0], hr.index[-1], freq="h")); hr = hr["2024-01-01":]
    snow = hr.groupby(hr.index.normalize()).agg(["max", "count"]); snow = snow["max"][snow["count"] > 18]
    d = json.loads((B.D / f"snotel_{st}.json").read_text())[0]["data"]; g = next(pd.Series({v["date"]: v.get("value") for v in e["values"]}, dtype=float) for e in d if e["stationElement"]["elementCode"] == "PREC")
    g.index = pd.to_datetime(g.index); g = g.asfreq("D").diff(); g = g[(g >= 0) & (g < 8)]; rows = {}
    for n, m in M.items():
        f = B.D / f"previous_{m}.json"
        if not f.exists(): continue
        for key, r in json.loads(f.read_text()).items():
            if not key.startswith(st): continue
            ix = pd.to_datetime(r["time"])
            for N in range(1, 8):
                s = pd.Series(r[f"precipitation_previous_day{N}"], ix, dtype=float) / 25.4; c = s.rolling(24, min_periods=24).sum()
                for e in ix[ix.hour == 0][1:]:
                    q = [c.get(e - pd.Timedelta(hours=h), np.nan) for h in (18, 12, 6, 0)]
                    if not np.isnan(q).any(): rows.setdefault((e - pd.Timedelta(days=1), N), {}).update({n: max(q), n + "_d": q[3]})
    hh = np.arange(65) * 6; low = hh[:-1]
    for y in range(2023, 2027):
        J = json.loads((B.D / f"gefsd_{y}.json").read_text()); j = J["points"].index(st)
        for run, s in J["runs"].items():
            r = pd.Timestamp(run)
            if r < pd.Timestamp(2024, 1, 15): continue
            A = {n: np.array([(s.get(str(h)) or {}).get(n, [np.nan] * 3)[j] for h in range(6, 217, 6)], float) for n in "pt"}; P = A["p"] / 25.4; cum = np.r_[0, np.cumsum(P)]; hx = hh[:len(cum)]; lo = hx[:-1]
            for k in range(7):
                if (r + pd.Timedelta(days=k), k + 1) not in rows: continue
                x, e = max((np.interp(z, hx, cum) - np.interp(max(0, z - 24), hx, cum), z) for z in (24 * k + 8 + 6 * n for n in range(1, 5))); w = np.clip(np.minimum(lo + 6, e) - np.maximum(lo, e - 24), 0, 6) / 6 * (P + .002)
                rows[(r + pd.Timedelta(days=k), k + 1)].update(gefs=x, gefs_d=np.interp(24 * k + 32, hx, cum) - np.interp(24 * k + 8, hx, cum), t=((A["t"] * w).sum() / w.sum() - 265.15) / 5)
    T = pd.DataFrame.from_dict(rows, orient="index"); T.index = pd.MultiIndex.from_tuples(T.index, names=["d", "N"]); T = T.reset_index(); T["m"] = T.d.map(snow); T["g"] = T.d.map(g); T["hill"] = HILL[st]; T["st"] = st; return T
def scale(T, n):
    """Each model's water times gauge/model over the other winters, days 1-3 ahead."""
    o = np.full(len(T), np.nan)
    for (h, w), i in T.groupby(["hill", "w"]).groups.items():
        q = T[(T.hill == h) & (T.w != w) & (T.N <= 3)][[n + "_d", "g"]].dropna(); o[T.index.get_indexer(i)] = T.loc[i, n] * q.g.sum() / q[n + "_d"].sum()
    return o
def fit(T, col, L=6):
    X = feats(pd.DataFrame({"x": T[col], "k": T.N - 1, "t": T.t}), "temperature"); y = (T.m >= L).astype(float).values; p = np.zeros(len(T)); a = np.zeros(len(T))
    for h in T.hill.unique():
        for w in T.w.unique(): i = ((T.hill == h) & (T.w == w)).values; o = ((T.hill == h) & (T.w != w)).values; p[i] = use(logit(X[o], y[o]), X[i]); a[i] = y[o].mean()
    return p, a, y
def line(T, new, old, avg, y):
    z = pd.DataFrame({"k": T.d.dt.strftime("%G%V"), "e": (old - y) ** 2 - (new - y) ** 2, "b": (avg - y) ** 2}).groupby("k").sum(); e, b = z.e.values, z.b.values; s = [e[j].sum() / b[j].sum() for j in (rng.choice(len(e), len(e)) for _ in range(3000))]
    return f"{e.sum() / b.sum():+.1%} (95% {np.percentile(s, 2.5):+.1%} to {np.percentile(s, 97.5):+.1%})"
def live(T, col):
    O = json.loads((ROOT / "odds.json").read_text()); p = np.zeros(len(T))
    for st in T.st.unique():
        i = (T.st == st).values; q = O[st]["temp"]; X = feats(pd.DataFrame({"x": T[col][i], "k": T.N[i] - 1, "t": T.t[i].clip(*q["range"])}), "temperature"); p[i] = np.minimum(use(np.array(q["day"]["6"]), X), [q["cap"]["6"][k - 1] for k in T.N[i]])
    return p
def main():
    T = pd.concat([pd.read_pickle(B.D / f"blend_{s}.pkl") for s in HILL], ignore_index=True); T["w"] = WIN(T.d)
    for n in ("gefs", *M):
        if n in T: T[n + "_s"] = scale(T, n)
    T["blend"] = T[["gfs_s", "ecmwf_s", "gem_s"]].mean(axis=1, skipna=False); T["blend4"] = T[["gfs_s", "ecmwf_s", "gem_s", "aifs_s"]].mean(axis=1, skipna=False); T["mix"] = (T.gefs_s + T.ecmwf_s + T.gem_s) / 3
    for tag, base, sub, cols in (("GFS + ECMWF + GEM", T, ["blend"], ("blend", "mix", "gfs_s", "ecmwf_s", "gem_s")), ("with AIFS, shorter record", T, ["blend4"], ("blend4", "blend", "aifs_s"))):
        D = base.dropna(subset=["gefs_s", "t", "m", *sub]).reset_index(drop=True); print(f"\n== {tag}: {len(D)} forecasts, {D.d.nunique()} days, {int((D.m >= 6).sum())} followed by 6 in, winters {dict(D.groupby('w').d.nunique())}")
        P, A, y = fit(D, "gefs_s"); print("  NOAA average against guessing the average", line(D, P, A, A, y)); R = {}
        for c in cols: R[c] = fit(D, c)[0]; print(f"  {c:8s} against NOAA average {line(D, R[c], P, A, y)}")
        c = sub[0]
        if c == "blend4": print("  blend4 against the three-model blend", line(D, R["blend4"], R["blend"], A, y))
        else: print("  blend against GFS single run (like for like)", line(D, R["blend"], R["gfs_s"], A, y))
        for h in HILL.values(): i = (D.hill == h).values; print(f"     {h:11s}{line(D[i], R[c][i], P[i], A[i], y[i])}")
        for a, b in ((1, 2), (3, 5), (6, 7)): i = D.N.between(a, b).values; print(f"     days {a}-{b}   {line(D[i], R[c][i], P[i], A[i], y[i])}")
        for w in sorted(D.w.unique()): i = (D.w == w).values; print(f"     {w}-{(w + 1) % 100}    {line(D[i], R[c][i], P[i], A[i], y[i])}")
        for L in (3, 12): p, a, yy = fit(D, "gefs_s", L); print(f"     {L} in      {line(D, fit(D, c, L)[0], p, a, yy)}")
        print("  today's live rule, limits applied, 6 in:")
        for q in (c, "gefs_s"): p = live(D, q); print(f"   fed {q}: error cut {line(D, p, A, A, y)}\n     " + pd.DataFrame({"p": p, "y": y}).groupby(pd.cut(p, [0, .1, .25, .4, .55, 1]), observed=True).agg(n=("y", "size"), said=("p", "mean"), happened=("y", "mean")).round(3).to_string().replace("\n", "\n     "))
if __name__ == "__main__": main() if sys.argv[1:] == ["join"] else build(B.STATION).to_pickle(B.D / f"blend_{B.STATION}.pkl")
