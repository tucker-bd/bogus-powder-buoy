"""The rule better.py picked: water plus 700 mb temperature, for 3 and 6 in on days 0-9. Also tests temperature on the page's two nearer boxes (days 0-2, 3-9).
STATION=978 python3 temp_rule.py for each hill, then python3 temp_rule.py join -> adds "temp" to ../odds.json and copies all odds into ../hills.json
12 in and days 10-15 keep the odds.py rule: temperature did not help 12 in, and was not tested past day 9."""
import json, re, sys
import numpy as np, pandas as pd
import backtest as B
from better import feats, table
from odds import HILL, POOL, ROOT, YR, boot, cv, logit
SP = ((0, 3), (3, 10))
def spans():
    st = B.STATION; hr = pd.Series(B.hourly()).sort_index(); hr = hr.reindex(pd.date_range(hr.index[0], hr.index[-1], freq="h"))
    fac = json.loads((B.D / f"odds_{st}.json").read_text())["wet"]["gfs05"]; rows = []; low = np.arange(64) * 6
    for y in YR:
        J = json.loads((B.D / f"gefsd_{y}.json").read_text()); j = J["points"].index(st)
        for run, s in J["runs"].items():
            r = pd.Timestamp(run); P, T = (np.array([s[str(h)].get(n, [np.nan] * 9)[j] for h in range(6, 385, 6)], float) for n in ("p", "t")); P = P / 25.4 * fac
            for n, (a, b) in enumerate(SP):
                t = hr[r + pd.Timedelta(days=a + 1):r + pd.Timedelta(days=b)]
                if not t.notna().mean() > .75: continue
                w = np.clip(np.minimum(low + 6, 24 * b + 8) - np.maximum(low, 24 * a + 8), 0, 6) / 6; i = w > 0; q = w[i] * (P[i] + .002); rows.append((y, n, (P[i] * w[i]).sum(), (T[i] * q).sum() / q.sum(), t.max()))
    S = pd.DataFrame(rows, columns=["y", "n", "x", "t", "m"]); S["t"] = (S.t - 265.15) / 5; return S
def main():
    T = table(); T = T[(T.k <= 9) & T.t.notna()].reset_index(drop=True); wet = T.x > .1; out = {"range": [round(float(v), 2) for v in T.t[wet].quantile([.01, .99])], "day": {}, "span": []}
    for L in (3, 6):
        y = (T.m >= L).astype(float).values; X = feats(T, "temperature"); T[f"h{L}"] = y; T[f"p{L}"] = cv(X, y, T.y.values)[0]; out["day"][str(L)] = [round(float(v), 4) for v in logit(X, y)]
    T.to_csv(B.D / f"temp_{B.STATION}.csv", index=False); S = spans(); print(HILL[B.STATION], "temperatures seen", [round(v * 5 - 8, 1) for v in out["range"]], "C")
    for n, (a, b) in enumerate(SP):
        t = S[S.n == n]; y = (t.m >= 6).astype(float).values; q = np.sqrt(t.x.values); X = np.column_stack([q, t.t, t.t ** 2, q * t.t, q * t.t ** 2]); p, c = cv(X, y, t.y.values); o, _ = cv(q[:, None], y, t.y.values)
        print(f"  box days {a}-{b - 1}: extra error cut from temperature {boot((o - y) ** 2 - (p - y) ** 2, (c - y) ** 2, t.y)}"); out["span"].append([round(float(v), 4) for v in logit(X, y)])
        z = pd.DataFrame({"p": p, "y": y}); print("    " + z.groupby(pd.cut(z.p, [0, .2, .4, .6, .8, 1]), observed=True).agg(n=("y", "size"), said=("p", "mean"), happened=("y", "mean")).round(2).to_string().replace("\n", "\n    "))
    (B.D / f"temp_{B.STATION}.json").write_text(json.dumps(out))
def join():
    Q = pd.concat([pd.read_csv(B.D / f"temp_{s}.csv") for s in POOL]); O = json.loads((ROOT / "odds.json").read_text()); new = {s: json.loads((B.D / f"temp_{s}.json").read_text()) for s in HILL}
    for s in new: new[s]["cap"] = {"3": [], "6": []}
    for L in (3, 6):
        for a, z in ((0, 0), (1, 3), (4, 6), (7, 9)):
            i = Q[(Q.k >= a) & (Q.k <= z)].nlargest(150, f"p{L}"); c = round(float(i[f"h{L}"].mean()), 2); print(f"{L} in, days {a}-{z}: 150 boldest calls (three hills) said {i[f'p{L}'].mean():.0%}, happened {c:.0%} -> cap")
            for s in new: new[s]["cap"][str(L)] += [c] * (z - a + 1)
    T = pd.read_csv(B.D / "temp_365.csv")          # Bridger Bowl: past day 3 its own 50 boldest calls came up 14 to 23 points short, so it gets its own, lower limits there
    for L in (3, 6):
        for a, z in ((4, 6), (7, 9)):
            i = T[(T.k >= a) & (T.k <= z)].nlargest(50, f"p{L}"); c = round(float(i[f"h{L}"].mean()), 2); new["365"]["cap"][str(L)][a:z + 1] = [min(c, new["365"]["cap"][str(L)][a])] * (z + 1 - a); print(f"Bridger Bowl, {L} in, days {a}-{z}: 50 boldest calls said {i[f'p{L}'].mean():.0%}, happened {c:.0%} -> its limit")
            q = O["365"]["cap"][str(L)]; q[a:] = [min(c, v) for v in q[a:]]          # and the water-only odds, days 10 to 15 included, can't go above it
    for s in O: O[s]["temp"] = new[s]
    (ROOT / "odds.json").write_text(json.dumps(O, indent=1) + "\n"); H = json.loads((ROOT / "hills.json").read_text())
    for h in H: q = O[h["snotel"].split(":")[0]]; h["odds"] = {k: q[k] for k in ("day", "span", "cap", "temp")}
    t = re.sub(r"\[\s+([-\d., \n]+?)\s+\]", lambda m: "[" + re.sub(r"\s+", " ", m[1]) + "]", json.dumps(H, indent=2, ensure_ascii=False)); json.loads(t); (ROOT / "hills.json").write_text(t + "\n")
if __name__ == "__main__": join() if sys.argv[1:] == ["join"] else main()
