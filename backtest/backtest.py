"""Does a wave-height "pop" at a Pacific buoy predict a powder day at an Idaho ski hill? (STATION=370 for Brundage, default Bogus Basin)

Rules fixed before results were looked at:
  Powder day  6 in or more in any 24 hours ending that day at the hill's SNOTEL station (rule in snow24.py)
              First run on midnight-to-midnight totals; switched to any-24-hours afterwards, at the owner's request
  Season      Nov 1 - Apr 15, winters 1999-00 to 2025-26 (from 2004-05 at Brundage)
  Pop         daily peak wave height >= T ft after a daily peak <= R x T in the prior 4 days,
              at least 4 days since the last pop
  Hit         a powder day in the 3-day window starting L days after the pop
  Luck        same pops scored against every OTHER winter's snow on the same calendar dates
  Claim       buoy 51101 (and 51001), T = 15 ft, 12-14 days, as published for Utah
  Search      every buoy/T/R/lag picked on winters to 2014-15, then checked on 2015-16 onward
p-values shuffle whole winters, so storm clustering inside a winter is kept.
"""
import json, multiprocessing as mp, os, pathlib, sys
import numpy as np, pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import snow24
D = pathlib.Path(__file__).parent / "data"
STATION = os.environ.get("STATION", "978"); HOURLY = "hourly_" if STATION == "978" else f"hourly_{STATION}_"
BUOYS = {"51101": "NW Hawaii 2", "51001": "NW Hawaii 1", "51000": "N Hawaii", "46006": "SE Papa",
         "46059": "W California", "46005": "W Washington", "46002": "W Oregon",
         "46001": "Gulf of Alaska", "46066": "S Kodiak", "46035": "Bering Sea",
         "51002": "SW Hawaii", "51003": "W Hawaii", "51004": "SE Hawaii", "46072": "Central Aleutians", "46073": "SE Bering Sea",
         "46078": "Albatross Bank", "46085": "Central Gulf of Alaska", "46089": "Tillamook OR", "46050": "Stonewall Bank OR",
         "46029": "Columbia River Bar", "46022": "Eel River CA", "46028": "Cape San Martin CA", "46042": "Monterey CA",
         "46047": "Tanner Bank CA", "46086": "San Clemente CA"}
SEASONS = [y for y in range(1999 if STATION == "978" else 2004, 2026) if (STATION, y) != ("365", 2023)]; SPLIT = 2015   # only Bogus has hourly depth before 2003-04; Brackett Creek has none for 2023-24
NDAY = 166                       # Nov 1 .. Apr 15 (non-leap)
LAGS = range(0, 21); W = 3; NPERM = 4000
rng = np.random.default_rng(978)

def buoy(b):
    out = []
    for f in sorted(D.glob(f"{b}_*")):
        t = pd.read_csv(f, sep=r"\s+", low_memory=False, dtype=str)
        t.columns = [c.lstrip("#") for c in t.columns]
        t = t[pd.to_numeric(t.iloc[:, 0], errors="coerce").notna()]
        y = t["YYYY"] if "YYYY" in t else t["YY"]
        idx = pd.to_datetime(y + "-" + t["MM"] + "-" + t["DD"] + " " + t["hh"], format="%Y-%m-%d %H", errors="coerce")
        out.append(pd.Series(pd.to_numeric(t["WVHT"], errors="coerce").values, index=idx))
    s = pd.concat(out); s = s[(s > 0) & (s < 25)]
    h = s.groupby(level=0).median().resample("h").median().rolling(3, min_periods=1, center=True).median()
    n = h.resample("D").count(); d = h.resample("D").max() * 3.28084
    return d.where(n >= 6)

def hourly():
    """Hourly 24-hour gains for every winter."""
    g = {}; day = json.loads((D / f"snotel_{STATION}.json").read_text())[0]["data"]
    for y in SEASONS: g.update(snow24.gains(json.loads((D / f"{HOURLY}{y}.json").read_text())[0]["data"], day))
    return g

def snow():
    d = json.load(open(D / f"snotel_{STATION}.json"))[0]["data"]
    s = pd.DataFrame({e["stationElement"]["elementCode"]:
                      pd.Series({v["date"]: v.get("value") for v in e["values"]}) for e in d}).astype(float)
    s.index = pd.to_datetime(s.index); s = s.sort_index().asfreq("D")
    x = s.diff()   # a daily value dated D covers day D (matches model precip at r=0.76; one day off gives 0.04)
    n = pd.Series(snow24.by_day(hourly())); n.index = pd.to_datetime(n.index)
    return pd.DataFrame({"new": n.reindex(x.index), "swe": x.WTEQ})

def pops(h, T, R):
    prior = h.shift(1).rolling(4, min_periods=2).min()
    c = h.index[(h >= T) & (prior <= R * T)]
    keep, last = [], None
    for d in c:
        if last is None or (d - last).days >= 4: keep.append(d); last = d
    return keep

def grid(series):
    g = np.full((len(SEASONS), NDAY), np.nan)
    for i, y in enumerate(SEASONS):
        g[i] = series.reindex(pd.date_range(f"{y}-11-01", periods=NDAY)).values
    return g

def table(plist, G, lag, w=W):
    """C[i,j]: pops of winter i that hit when scored on winter j's snow; n[i]: pops scored."""
    S = len(SEASONS); C = np.zeros((S, S)); n = np.zeros(S)
    for d in plist:
        y = d.year if d.month >= 8 else d.year - 1
        if y not in SEASONS: continue
        k = (d - pd.Timestamp(y, 11, 1)).days + lag
        if k < 0 or k + w > NDAY: continue
        i = SEASONS.index(y); n[i] += 1; C[i] += G[:, k:k + w].max(axis=1)
    return C, n

def score(C, n, sel, perms=None):
    ii = np.flatnonzero(sel); c = C[np.ix_(ii, ii)]; N = n[ii].sum(); m = len(ii)
    if N == 0: return dict(pops=0, hits=0, rate=np.nan, luck=np.nan, z=0., p=np.nan), None
    P = np.array([rng.permutation(m) for _ in range(NPERM)]) if perms is None else perms
    null = c[np.arange(m), P].sum(axis=1); hits = np.trace(c)
    off = (c.sum() - hits) / (m - 1); sd = max(null.std(), 1e-9)
    return dict(pops=int(N), hits=int(hits), rate=hits / N, luck=off / N, z=(hits - null.mean()) / sd,
                p=(1 + (null >= hits).sum()) / (1 + NPERM)), (null - null.mean()) / sd

def clim(g):
    """Anomaly from the 31-day smoothed normal for that calendar date."""
    return g - pd.Series(np.nanmean(g, axis=0)).rolling(31, center=True, min_periods=1).mean().values

def one(b_, h, G, P, train, test, Y, perm):
    rows, mx = [], np.full(NPERM, -9.); mxl = mx.copy()
    for T in (10, 12, 15, 18, 22):
        for R in (.5, .67):
            p = pops(h, T, R)
            for lag in LAGS:
                C, n = table(p, G, lag); r, z = score(C, n, train, P)
                if r["pops"] < 20: continue
                mx = np.maximum(mx, z)
                if lag >= 7: mxl = np.maximum(mxl, z)
                t, _ = score(C, n, test)
                rows.append(dict(buoy=b_, T=T, R=R, lag=lag, **r, **{"t_" + k: v for k, v in t.items()}))
    full = h.asfreq("D"); r0, pv = [], []
    for lag in LAGS:
        X = clim(grid(full.shift(lag, freq="D"))); ok = np.isfinite(X); x = np.where(ok, X, 0)
        def corr(y):
            k = ok & np.isfinite(y); return np.corrcoef(x[k], y[k])[0, 1]
        r = corr(Y); null = np.array([corr(Y[q_]) for q_ in perm])
        r0.append(r); pv.append((1 + (np.abs(null) >= abs(r)).sum()) / 401)
    return rows, mx, mxl, r0, pv

if __name__ == "__main__":
    s = snow(); H = {b: buoy(b) for b in BUOYS}
    a, b = H["51101"].align(H["51001"], join="inner"); k = a.notna() & b.notna()
    print(f"51101 vs 51001: {k.sum()} shared days, r={a[k].corr(b[k]):.3f}, identical={np.mean(a[k]==b[k]):.1%}")
    yr = np.array(SEASONS); allw = yr >= 0; train = yr < SPLIT; test = ~train
    Gs = {"6in day": grid(s.new >= 6), "3in day": grid(s.new >= 3), "1in water/3 days": grid(s.swe.clip(lower=0).rolling(3).sum() >= 1)}
    G = Gs["6in day"]
    print("powder days per winter:", dict(zip(SEASONS, G.sum(axis=1).astype(int))), "mean", round(G.sum(axis=1).mean(), 1))
    cov = pd.DataFrame({b: np.isfinite(grid(H[b])).mean(axis=1) for b in BUOYS}, index=SEASONS)
    print("\nbuoy coverage by winter\n", (cov * 100).round().astype(int).to_string())

    print("\n== 1. PUBLISHED CLAIM, all winters ==")
    for b_ in ("51101", "51001"):
        for T, R in ((15, .5), (15, .67), (12, .67)):
            p = pops(H[b_], T, R)
            for nm, g in Gs.items():
                for lag, w in ((12, 3), (10, 7)):
                    r, _ = score(*table(p, g, lag, w), allw)
                    print(f"{b_} T={T} R={R} {nm:17s} days {lag}-{lag+w-1}: pops {r['pops']:3d} hits {r['hits']:3d} "
                          f"rate {r['rate']:.0%} luck {r['luck']:.0%} p={r['p']:.3f}")

    print("\n== 2. SEARCH on winters before", SPLIT, "==")
    m = train.sum(); P = np.array([rng.permutation(m) for _ in range(NPERM)])
    Y = clim(grid(s.swe.clip(lower=0).rolling(3).sum().shift(-2)))   # window starts on day k
    perm = [rng.permutation(len(SEASONS)) for _ in range(400)]
    with mp.Pool() as pool:
        res = pool.starmap(one, [(b_, H[b_], G, P, train, test, Y, perm) for b_ in BUOYS])
    rows = [x for r_ in res for x in r_[0]]
    mx = np.max([r_[1] for r_ in res], axis=0); mxl = np.max([r_[2] for r_ in res], axis=0)
    q = pd.DataFrame(rows)
    q["p_search"] = [(1 + (mx >= z).sum()) / (1 + NPERM) for z in q.z]
    q["p_search7"] = [(1 + (mxl >= z).sum()) / (1 + NPERM) for z in q.z]
    pd.set_option("display.width", 250)
    print(len(q), "rules tried")
    print("best, any lag\n", q.nlargest(12, "z").round(3).to_string(index=False))
    print("best, 7+ days out\n", q[q.lag >= 7].nlargest(12, "z").round(3).to_string(index=False))
    far = q[q.lag >= 7]; near = q[q.lag <= 5]
    for nm, z in (("lag 0-5", near), ("lag 7-20", far)):
        v = z.dropna(subset=["t_z"]); print(nm, "train/test z agreement r =", round(v.z.corr(v.t_z), 3))

    print("\n== 3. CORRELATION: wave height vs 3-day water gain, by lag, all winters ==")
    out = {b_: r_[3] for b_, r_ in zip(BUOYS, res)}; sig = {b_: r_[4] for b_, r_ in zip(BUOYS, res)}
    print(pd.DataFrame(out, index=LAGS).round(2).to_string()); print("p\n", pd.DataFrame(sig, index=LAGS).round(3).to_string())
    q.to_csv(D / "search.csv", index=False)
