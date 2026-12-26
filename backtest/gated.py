"""Does adding pressure tendency, wind direction and cold/warm air make the Oregon/Washington buoy rule better?
Fixed before looking. Old rule = nearterm.py (waves + lowest pressure). Everything is fit on winters before 2015-16 and graded on winters after.
  tendency   today's mean pressure at the five buoys minus yesterday's (scaled like the rest); falling = below zero
  wind       average west-to-east and south-to-north wind at the buoys (southwest = both positive)
  cold       the hill station's own temperature at the end of the day. Stands in for snow level: no archive of past freezing levels here
Hard gate, as proposed: the old rule's stormiest tenth of days, kept only if pressure is falling and the station is at 32 F or colder."""
import json, numpy as np, pandas as pd
import backtest as B
from nearterm import IDS, W, P, auc, days, fut, logit, scale, tr, win, zp, zw
rng = np.random.default_rng(7)

def met(b):
    out = []
    for f in sorted(B.D.glob(f"{b}_*")):
        t = pd.read_csv(f, sep=r"\s+", low_memory=False, dtype=str); t.columns = [c.lstrip("#") for c in t.columns]
        t = t[pd.to_numeric(t.iloc[:, 0], errors="coerce").notna()]
        n = lambda *c: pd.to_numeric(t[next(x for x in c if x in t)], errors="coerce").values
        y = t["YYYY"] if "YYYY" in t else t["YY"]; i = pd.to_datetime(y + "-" + t["MM"] + "-" + t["DD"], errors="coerce")
        d, s, p = n("WDIR", "WD"), n("WSPD"), n("PRES", "BAR"); bad = (d > 360) | (s > 60); r = np.radians(d)
        out.append(pd.DataFrame({"u": np.where(bad, np.nan, -s * np.sin(r)), "v": np.where(bad, np.nan, -s * np.cos(r)), "p": np.where((p > 940) & (p < 1060), p, np.nan)}, index=i))
    return pd.concat(out).groupby(level=0).mean()

M = {b: met(b) for b in IDS}; col = lambda c: pd.DataFrame({b: M[b][c] for b in IDS})
full = pd.date_range("1999-10-01", "2026-05-01")
(tend, *S1) = scale(col("p").reindex(full).diff()); raw_t = col("p").reindex(full).diff().mean(axis=1).reindex(days)
(u, *S2), (v, *S3) = scale(col("u")), scale(col("v"))
d = json.loads((B.D / f"snotel_{B.STATION}.json").read_text())[0]["data"]
T = next(pd.Series({x["date"]: x.get("value") for x in e["values"]}, dtype=float) for e in d if e["stationElement"]["elementCode"] == "TOBS")
T.index = pd.to_datetime(T.index); T = T.where((T > -45) & (T < 75)).reindex(days); zt = (T - T[tr].mean()) / T[tr].std()
sets = {"old rule": [zw, zp], "+ tendency": [zw, zp, tend], "+ wind": [zw, zp, u, v], "+ cold": [zw, zp, zt], "+ all": [zw, zp, tend, u, v, zt]}
allx = pd.concat(sets["+ all"], axis=1); y = (fut >= 6).astype(float).where(fut.notna()); k = allx.notna().all(axis=1) & y.notna(); a, b = k & tr, k & ~tr
yb = y[b].values; wb = win[b].values; U = np.unique(wb); ref = np.mean((y[a].mean() - yb) ** 2); pr = {}
print(f"station {B.STATION}: {int(a.sum())} older days, {int(b.sum())} newer days; 6 in within 3 days {yb.mean():.1%} of newer days")
js = [np.concatenate([np.flatnonzero(wb == q) for q in rng.choice(U, len(U))]) for _ in range(1500)]
for n, X in sets.items():
    X = pd.concat(X, axis=1); f = logit(X[a].values, y[a].values); p = pr[n] = f(X[b].values)
    e = (pr["old rule"] - yb) ** 2 - (p - yb) ** 2; bs = [e[j].mean() / ref for j in js]
    print(f"  {n:11s} ranking score {auc(p, yb):.3f}  error cut vs normal {1 - np.mean((p - yb) ** 2) / ref:+.1%}"
          + ("" if n == "old rule" else f"  gain over old rule {e.mean() / ref:+.1%} (95% {np.percentile(bs, 2.5):+.1%} to {np.percentile(bs, 97.5):+.1%})"))
X = pd.concat([zw, zp], axis=1); f = logit(X[a].values, y[a].values); cut = np.quantile(f(X[a].values), .9)
old = pr["old rule"] >= cut; fall, cold = raw_t[b].values < 0, T[b].values <= 32
print("  watch days          days  right  caught of all powder windows")
for n, g in {"old rule": old, "+ falling": old & fall, "+ cold": old & cold, "+ both (hard gate)": old & fall & cold}.items():
    print(f"  {n:18s} {g.sum():5d}  {yb[g].mean():5.0%}  {yb[g].sum() / yb.sum():5.0%}")
# Weights for the live page's trial line, added to the file nearterm.py writes (run that first)
f = B.pathlib.Path(__file__).parent.parent / {"978": "coast_bogus.json", "370": "coast_brundage.json", "450": "coast_sunvalley.json", "365": "coast_bridger.json"}[B.STATION]
X6 = pd.concat(sets["+ all"], axis=1); g6 = logit(X6[a].values, y[a].values); L = lambda q: float(np.log(q / (1 - q))); w0 = L(g6(np.zeros((1, 6)))[0])
pack = lambda s: {b_: [round(float(s[0][b_]), 3), round(float(s[1][b_]), 3)] for b_ in IDS}
c = json.loads(f.read_text()); c["trial"] = {"tend": pack(S1), "u": pack(S2), "v": pack(S3), "t": [round(float(T[tr].mean()), 2), round(float(T[tr].std()), 2)], "w": [round(w0, 4)] + [round(L(g6(np.eye(6)[[n]])[0]) - w0, 4) for n in range(6)]}
f.write_text(json.dumps(c, indent=1) + "\n")
drop = old & ~(fall & cold); print(f"  dropped by the gate: {drop.sum()} days, of which {int(yb[drop].sum())} did get powder")
