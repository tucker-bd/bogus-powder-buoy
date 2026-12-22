"""Most new snow in any 24 hours, from a SNOTEL station's hourly readings. Shared by update.py and the backtests.
A gain is depth now minus depth 24 hours ago, on 5-hour medians (one-hour sensor spikes drop out), and only counts if the
station's water readings rose at least 0.2 in over the same 24 hours. Anything past 20 in of depth per inch of water is a sensor fault. Snow is credited to the day the 24 hours end."""
import datetime as dt, statistics as st
H = dt.timedelta(hours=1)

def clean(vals, hi):
    v = {dt.datetime.fromisoformat(x["date"]): x["value"] for x in vals if x.get("value") is not None and 0 <= x["value"] <= hi}
    out = {}
    for t in v:
        w = [v[u] for u in (t - 2 * H, t - H, t, t + H, t + 2 * H) if u in v]
        if len(w) >= 3: out[t] = st.median(w)
    return out

def gains(data):
    """{hour: inches gained over the 24 hours ending then} from the API's 'data' list."""
    s = {e["stationElement"]["elementCode"]: e["values"] for e in data}
    d, w, p = clean(s.get("SNWD", []), 250), clean(s.get("WTEQ", []), 100), clean(s.get("PREC", []), 100); out = {}
    for t in d:
        a = t - 24 * H
        if a not in d: continue
        water = [x[t] - x[a] for x in (w, p) if t in x and a in x]
        if not water: continue
        gain, w24 = max(0, d[t] - d[a]), max(water)
        if gain >= 3 and gain > 20 * w24: continue            # too fluffy to be snow: a glitching depth sensor, so unknown
        out[t] = gain if w24 >= .2 else 0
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
