"""Normal odds of 6 in within any 24 hours, for stretches of 3, 7 and 6 days, Nov 1 - Apr 15; and how the new rule compares with calendar days."""
import json, numpy as np, pandas as pd
import backtest as B, snow24
g = B.hourly(); hr = pd.Series(g).sort_index(); hr = hr.reindex(pd.date_range(hr.index[0], hr.index[-1], freq="h"))
for k in (3, 7, 6):
    n = 24 * (k - 1) + 1; r = hr.rolling(n, min_periods=int(n * .75)).max()
    v = np.concatenate([r.reindex(pd.date_range(f"{y}-11-01", periods=B.NDAY - k) + pd.Timedelta(days=k)).values for y in B.SEASONS]); v = v[np.isfinite(v)]
    print(k, "days:", len(v), "stretches", round(np.mean(v >= 6), 3))
new = B.snow().new; G = B.grid(new >= 6); print("days a 24-hour spell of 6 in ended, per winter", round(G.sum(1).mean(), 1), "missing days", int(B.grid(new.isna()).sum()))
c = [len([1 for t, v in snow24.storms({t: v for t, v in g.items() if pd.Timestamp(y, 11, 1) <= t < pd.Timestamp(y + 1, 4, 16)}, 6)]) for y in B.SEASONS]
print("separate powder days per winter", c, "mean", round(np.mean(c), 1))
d = json.load(open(B.D / f"snotel_{B.STATION}.json"))[0]["data"]; s = {e["stationElement"]["elementCode"]: pd.Series({pd.Timestamp(v["date"]): v.get("value") for v in e["values"]}).astype(float) for e in d}["SNWD"]
ok = n = 0
for t, v in snow24.storms(g, 6):
    e = pd.Timestamp(t - pd.Timedelta(hours=1)).normalize(); lo, hi = s.get(e - pd.Timedelta(days=2)), max(s.get(e, 0), s.get(e + pd.Timedelta(days=1), 0))
    n += 1; ok += hi - lo >= v / 2
print("spells of 6 in where USDA's checked daily depth also rose at least half as much:", ok, "of", n)
