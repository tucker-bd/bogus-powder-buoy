"""Most new snow in any 24 hours, from a SNOTEL station's hourly readings. Shared by update.py and the backtests.
A gain is depth now minus depth 24 hours ago, on 5-hour medians (one-hour sensor spikes drop out), and only counts if the
station's water readings rose at least 0.2 in over the same 24 hours. Anything past 20 in of depth per inch of water is a sensor fault. Snow is credited to the day the 24 hours end.
Depth sensors drop out most in heavy snow, so gaps up to 24 hours are bridged in a straight line, using USDA's checked daily
value (the reading at the end of that day) as a midnight anchor. Skipping those hours would hide snowy days."""
import datetime as dt, statistics as st
H = dt.timedelta(hours=1)

def clean(vals, hi, daily=()):
    v = {dt.datetime.fromisoformat(x["date"]): x["value"] for x in vals if x.get("value") is not None and 0 <= x["value"] <= hi}
    lo, end = (min(v), max(v)) if v else (None, None)
    for x in daily:
        t = dt.datetime.fromisoformat(x["date"][:10]) + 24 * H
        if x.get("value") is not None and 0 <= x["value"] <= hi and v and lo < t < end: v.setdefault(t, x["value"])
    ts = sorted(v)
    for a, b in zip(ts, ts[1:]):
        n = round((b - a) / H)
        if 1 < n <= 25:
            for i in range(1, n): v[a + i * H] = v[a] + (v[b] - v[a]) * i / n
    out = {}
    for t in v:
        w = [v[u] for u in (t - 2 * H, t - H, t, t + H, t + 2 * H) if u in v]
        if len(w) >= 3: out[t] = st.median(w)
    return out

def gains(data, daily=()):
    """{hour: inches gained over the 24 hours ending then} from the API's hourly and daily 'data' lists."""
    s = {e["stationElement"]["elementCode"]: e["values"] for e in data}
    q = {e["stationElement"]["elementCode"]: e["values"] for e in daily}
    d, w, p = (clean(s.get(k, []), hi, q.get(k, [])) for k, hi in (("SNWD", 250), ("WTEQ", 100), ("PREC", 100))); out = {}
    for t in d:
        a = t - 24 * H
        if a not in d: continue
        water = [x[t] - x[a] for x in (w, p) if t in x and a in x]
        if not water: continue
        gain, w24 = max(0, d[t] - d[a]), max(water)
        if gain >= 3 and gain > 20 * w24: continue            # too fluffy to be snow: a glitching depth sensor, so unknown
        out[t] = round(gain, 1) if w24 >= .195 else 0
    return out

def by_day(g):
    """{date: most in any 24 hours ending that day}, for days with at least 18 hourly readings. Midnight ends the day before."""
    day = {}
    for t, v in g.items(): day.setdefault((t - H).date(), []).append(v)
    return {d: max(v) for d, v in day.items() if len(v) >= 18}

def storms(g, least):
    """Separate 24-hour spells of at least `least` inches, biggest first, no hour counted twice."""
    out = []
    for t, v in sorted(g.items(), key=lambda x: (-x[1], x[0])):
        if v < least: break
        if all(abs(t - u) >= 24 * H for u, _ in out): out.append((t, v))
    return out
