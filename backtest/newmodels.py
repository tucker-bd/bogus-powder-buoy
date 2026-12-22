"""Should ICON (Germany) or NOAA's AI model join the blend? Data: fetch_runs.py runs dwd_icon / ncep_aigfs025, forecasts as issued this fall, graded on the USDA gauges.
Set before looking: a model goes in only if, added to the four-model blend, it cuts the error in daily water over days 1-8 at the three hills together by more than
noise (95% range above zero, resampling whole weeks), and no single range gets clearly worse. Each model is scaled on the other weeks, as in models.py, and each
candidate is judged only on days it has. NOAA's AI model is tested on its single run (AIGFS); the live page would use its 31-run version (AIGEFS), which has no archive as issued."""
import json, numpy as np, pandas as pd
from backtest import D
from models import G, H, scaled
rng = np.random.default_rng(5)
N = {"ncep_gfs013": "GFS", "ecmwf_ifs025": "ECMWF", "cmc_gem_gdps_15km": "GEM", "ecmwf_aifs025_single": "AIFS", "dwd_icon": "ICON", "ncep_aigfs025": "NOAA AI"}
rows = [(n, h, (pd.Timestamp(d) - pd.Timestamp(run)).days, pd.Timestamp(d), x, G[h][pd.Timestamp(d)]) for m, n in N.items() for run, o in json.loads((D / f"runs_{m}.json").read_text()).items()
        for h, v in o.items() for d, x in v.items() if d >= "2026-10-01" and pd.Timestamp(d) in G[h].index]
R = pd.DataFrame(rows, columns="m h lead day f o".split()); T = R[R.lead >= 0].pivot_table(index=["h", "lead", "day", "o"], columns="m", values="f").reset_index(); four = ["GFS", "ECMWF", "GEM", "AIFS"]
BK = ((0, 0), (1, 2), (3, 5), (6, 8))
def test(add):
    P = []
    for a, b in BK:                                              # scale within each range, as models.py does
        t = T[(T.lead >= a) & (T.lead <= b)].dropna(subset=four + add).copy()
        if not len(t): continue
        w = t.day.dt.isocalendar().week; S = pd.DataFrame({c: scaled(t, w, c) for c in four + add})
        mean = t.groupby("h").o.transform("mean"); P.append(pd.DataFrame({"r": f"{a}-{b}", "h": t.h, "w": w, "o": t.o, "b": (t.o - mean) ** 2, "old": S[four].mean(axis=1), "new": S.mean(axis=1), **{c: S[c] for c in add}}))
    P = pd.concat(P); P["e"] = (P.o - P.old) ** 2 - (P.o - P.new) ** 2
    def line(q):
        g = q.groupby("w")[["e", "b"]].sum(); J = rng.integers(0, len(g), (2000, len(g))); s = g.e.values[J].sum(1) / g.b.values[J].sum(1)
        return f"n={len(q):4d}  four models {1 - ((q.o - q.old) ** 2).sum() / q.b.sum():+.2f}  with it {1 - ((q.o - q.new) ** 2).sum() / q.b.sum():+.2f}  change {q.e.sum() / q.b.sum():+.3f} (95% {np.percentile(s, 2.5):+.3f} to {np.percentile(s, 97.5):+.3f})"
    days = T.dropna(subset=four + add).day; print(f"\n== {' + '.join(add)}: {days.min():%b %d} to {days.max():%b %d}, {P.w.nunique()} weeks\n  days 1-8  {line(P[P.r != '0-0'])}   <- the test")
    for r, q in P.groupby("r"): print(f"  days {r}  {line(q)}" + "".join(f"  {c} alone {1 - ((q.o - q[c]) ** 2).sum() / q.b.sum():+.2f}" for c in add))
    for h, q in P[P.r != "0-0"].groupby("h"): print(f"  {H[h]:10s} {line(q)}")
if __name__ == "__main__":
    test(["ICON"]); test(["NOAA AI"]); test(["ICON", "NOAA AI"])
    print("\nScale factors (gauge / model, Nov-Apr, all winters on file)")
    for m in ("dwd_icon", "ncep_aigfs025", "ncep_aigefs025_ensemble_mean"):
        s = json.loads((D / f"stitched_{m}.json").read_text())
        for h in H:
            f = pd.Series(s[h]); f.index = pd.to_datetime(f.index); z = pd.DataFrame({"f": f, "o": G[h]}).dropna(); z = z[z.index.month.isin([11, 12, 1, 2, 3, 4])]
            print(f"  {m:30s}{H[h]:10s} {z.o.sum() / z.f.sum():.2f}  ({len(z)} days)  " + "  ".join(f"{y}: {q.o.sum() / q.f.sum():.2f}" for y, q in z.groupby(z.index.year - (z.index.month < 8)) if len(q) > 25))
