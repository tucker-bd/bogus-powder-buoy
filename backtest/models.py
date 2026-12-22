"""Which weather models get the water right, and what is the best way to correct them? Data: fetch_runs.py, graded on the USDA gauges."""
import json, numpy as np, pandas as pd
from backtest import D
H = {"978": "Bogus", "370": "Brundage", "450": "Sun Valley"}; rng = np.random.default_rng(3)
def gauge(h):
    d = json.loads((D / f"snotel_{h}.json").read_text())[0]["data"]
    p = next(pd.Series({v["date"]: v.get("value") for v in e["values"]}, dtype=float) for e in d if e["stationElement"]["elementCode"] == "PREC")
    p.index = pd.to_datetime(p.index); x = p.asfreq("D").diff(); return x[(x >= 0) & (x < 8) & ~((x.index.month == 10) & (x.index.day == 1))]
G = {h: gauge(h) for h in H}
N = {"ncep_gfs013": "GFS", "ecmwf_ifs025": "ECMWF", "cmc_gem_gdps_15km": "GEM", "ecmwf_aifs025_single": "AIFS", "ncep_nbm_conus": "NBM", "ncep_hrrr_conus": "HRRR"}
rows = []
for m, n in N.items():
    for run, o in json.loads((D / f"runs_{m}.json").read_text()).items():
        r = pd.Timestamp(run)
        for h, v in o.items():
            for d, x in v.items():
                k = (pd.Timestamp(d) - r).days
                if k >= 0 and pd.Timestamp(d) in G[h].index: rows.append((n, h, r, k, pd.Timestamp(d), x, G[h][pd.Timestamp(d)]))
R = pd.DataFrame(rows, columns="m h run lead day f o".split()); R = R[R.day >= "2026-10-01"]
T = R.pivot_table(index=["h", "lead", "day", "o"], columns="m", values="f").reset_index()
# Each model is scaled by its total against the gauge on the OTHER weeks (leave one week out), so all are judged on timing and size, not on running wet.
wk = T.day.dt.isocalendar().week
def scaled(t, w, c):
    out = pd.Series(np.nan, index=t.index)
    for q in w.unique():
        for h in t.h.unique():
            i = (w == q) & (t.h == h); j = (w != q) & (t.h == h) & t[c].notna(); out[i] = t[c][i] * t.o[j].sum() / max(t[c][j].sum(), .1)
    return out
BL = {"now: GFS+ECMWF+GEM": ["GFS", "ECMWF", "GEM"], "now + AIFS": ["GFS", "ECMWF", "GEM", "AIFS"], "ECMWF+AIFS": ["ECMWF", "AIFS"], "now + NBM": ["GFS", "ECMWF", "GEM", "NBM"], "now + AIFS + NBM": ["GFS", "ECMWF", "GEM", "AIFS", "NBM"], "now + HRRR": ["GFS", "ECMWF", "GEM", "HRRR"], "now + AIFS + HRRR": ["GFS", "ECMWF", "GEM", "AIFS", "HRRR"]}
print("== This season's forecasts as issued, Oct 1 to Dec 20, 2026, three hills. Error cut = share of daily water variance explained (1 = perfect, 0 = no better than the average day)")
for a, b in ((0, 0), (1, 2), (3, 5), (6, 8), (10, 14)):
    t = T[(T.lead >= a) & (T.lead <= b)].copy(); w = wk[t.index]; use = [c for c in N.values() if t[c].notna().mean() > .8] ; t = t.dropna(subset=use); w = w[t.index]
    S = pd.DataFrame({c: scaled(t, w, c) for c in use}); mean = t.groupby("h").o.transform("mean"); base = ((t.o - mean) ** 2); sk = lambda p: 1 - ((t.o - p) ** 2).sum() / base.sum()
    print(f"\n{a}-{b} days ahead ({t.day.nunique()} days, {len(t)} forecasts, usual ratio gauge/model " + ", ".join(f"{c} {t.o.sum() / t[c].sum():.2f}" for c in use) + ")")
    for c in use: print(f"  {c:22s} match r {np.corrcoef(S[c], t.o)[0, 1]:.2f}  error cut {sk(S[c]):+.2f}")
    old = S[["GFS", "ECMWF", "GEM"]].mean(axis=1) if {"GFS", "ECMWF", "GEM"} <= set(use) else None
    U = w.unique(); J = [np.concatenate([np.flatnonzero(w.values == q) for q in rng.choice(U, len(U))]) for _ in range(800)]
    for n, c in BL.items():
        if old is None or not set(c) <= set(use): continue
        p = S[c].mean(axis=1); e = ((t.o - old) ** 2 - (t.o - p) ** 2).values; g = [e[j].sum() / base.values[j].sum() for j in J]
        print(f"  {n:22s} match r {np.corrcoef(p, t.o)[0, 1]:.2f}  error cut {sk(p):+.2f}" + ("" if n.startswith("now:") else f"  change {e.sum() / base.sum():+.3f} (95% {np.percentile(g, 2.5):+.3f} to {np.percentile(g, 97.5):+.3f})"))
print("\n== Correcting wet/dry models: which factor best predicts the next 16 days' water? (short-range record, Nov-Apr, forecasts made every 8 days)")
for m, n in (("ncep_gfs013", "GFS"), ("ecmwf_ifs025", "ECMWF"), ("cmc_gem_gdps", "GEM")):
    s = json.loads((D / f"stitched_{m}.json").read_text()); E = {}
    for h in H:
        f = pd.Series(s[h]); f.index = pd.to_datetime(f.index); z = pd.DataFrame({"f": f, "o": G[h]}).dropna(); win = z[z.index.month.isin([11, 12, 1, 2, 3, 4])]
        print(f"  {n:6s}{H[h]:11s} gauge/model by winter " + "  ".join(f"{y}: {q.o.sum() / q.f.sum():.2f}" for y, q in win.groupby(win.index.year - (win.index.month < 8)) if len(q) > 40))
        for t0 in win.index[::8]:
            nx, tr, past = z[t0:t0 + pd.Timedelta(days=15)], z[t0 - pd.Timedelta(days=92):t0 - pd.Timedelta(days=1)], win[:t0 - pd.Timedelta(days=1)]
            if len(nx) < 12 or len(tr) < 60 or len(past) < 120 or tr.f.sum() < 1: continue
            L = past.o.sum() / past.f.sum(); q90 = np.clip(tr.o.sum() / tr.f.sum(), .7, 1.7); wt = tr.f.sum()
            for k, c in {"none": 1, "last 90 days (now)": q90, "all past winters": L, "half and half": (L + q90) / 2, "winters, nudged by 90 days": (L * 10 + tr.o.sum()) / (10 + wt)}.items():
                E.setdefault(k, []).append((nx.f.sum() * c, nx.o.sum(), ((nx.f * c - nx.o) ** 2).sum()))
    if E:
        for k, v in E.items(): v = np.array(v); print(f"    {n:6s}{k:28s} 16-day miss {np.abs(v[:, 0] - v[:, 1]).mean():.2f} in  daily squared error {v[:, 2].mean():.3f}  (n={len(v)})")
