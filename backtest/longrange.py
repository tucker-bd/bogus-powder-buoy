"""Same long-range pop rule at every buoy: 15 ft after half that, 6 in day at Bogus. Each buoy also at its own 'big' height
(90th percentile of older-winter daily peaks, after a drop to the median). Older = before 2015-16, newer = after."""
import numpy as np, pandas as pd
import backtest as B
s = B.snow(); G = B.grid(s.new >= 6); yr = np.array(B.SEASONS); al = yr >= 0; tr = yr < B.SPLIT; rows = []
for b, nm in B.BUOYS.items():
    h = B.buoy(b); g = h[(h.index.month >= 11) | (h.index.month <= 4)]; g = g[g.index < "2015-08"]
    for rule, T, R in (("15 ft, half", 15, .5), ("own size", g.quantile(.9), g.median() / g.quantile(.9))):
        p = B.pops(h, T, R)
        for lag, w in ((12, 3), (10, 7), (7, 14)):
            C, n = B.table(p, G, lag, w); r, a, z = (B.score(C, n, m)[0] for m in (al, tr, ~tr))
            rows.append(dict(rule=rule, buoy=b, where=nm, ft=round(T, 1), days=f"{lag}-{lag+w-1}", pops=r["pops"], hits=r["hits"], rate=r["rate"], luck=r["luck"], p=r["p"],
                             older=a["rate"] - a["luck"], newer=z["rate"] - z["luck"]))
q = pd.DataFrame(rows).round(3); q = q[q.pops >= 20]
pd.set_option("display.width", 200)
for (r, d), x in q.groupby(["rule", "days"]): print(f"\n{r}, {d} days: {len(x)} buoys, {(x.p<.05).sum()} under p=.05\n", x.drop(columns=["rule", "days"]).sort_values("p").head(7).to_string(index=False))
print("\nHawaii NW pair\n", q[q.buoy.isin(["51101", "51001", "51000"])].to_string(index=False)); print("rules", len(q), "expected under .05 by luck", round(len(q) * .05, 1), "got", (q.p < .05).sum(), "smallest p", q.p.min())
