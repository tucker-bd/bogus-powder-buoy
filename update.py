"""Fetch forecasts, buoy and snow station data for each hill in hills.json and write one self-contained page per hill.
Standard library only. Run: python3 update.py"""
import datetime as dt, functools, html, json, math, pathlib, re, statistics as st, sys, urllib.request, time
from zoneinfo import ZoneInfo
import snow24, verify

ROOT = pathlib.Path(__file__).parent
MODELS = {"gfs05": "GFS (US)", "ncep_aigefs025": "AIGEFS (US AI)", "ecmwf_ifs025": "ECMWF (Europe)", "ecmwf_aifs025": "AIFS (Europe's AI)", "gem_global": "GEM (Canada)"}
LEVELS = (3, 6, 12)
SPANS = ((0, 3), (3, 10), (10, 16))

DOWN = set()                    # sites that already failed three times this run get one try each after that
@functools.lru_cache(None)      # hills share the same buoys
def get(url, raw=False):
    err = None; site = url.split("/")[2]
    for n in range(1 if site in DOWN else 3):
        t0 = time.time()
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "powder-page/1.0"}), timeout=25).read()
            return b.decode() if raw else json.loads(b)
        except Exception as e: err = e
        finally:
            if time.time() - t0 > 8: print(f"slow: {time.time() - t0:.0f} s, try {n + 1}, {url[:90]} {url.split('models=')[-1][:20] if 'models=' in url else ''}", file=sys.stderr, flush=True)
    if "timed out" in str(err): DOWN.add(site)
    raise RuntimeError(f"{url.split('?')[0]}: {err}")

def station(h, today):
    y = today.year if today.month >= 10 else today.year - 1
    u = ("https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?stationTriplets=" + h["snotel"] +
         f"&elements=WTEQ,SNWD,PREC,TOBS&duration=DAILY&beginDate={y}-10-01&endDate={today}")
    raw = get(u)[0]["data"]; s = {e["stationElement"]["elementCode"]: {v["date"][:10]: v.get("value") for v in e["values"]} for e in raw}
    out, prev = [], None
    for d in sorted(s["SNWD"]):
        r = {"d": d, "depth": s["SNWD"][d], "swe": s["WTEQ"].get(d), "prec": s["PREC"].get(d)}
        if prev and None not in (r["depth"], prev["depth"], r["swe"], prev["swe"], r["prec"], prev["prec"]):
            r["wet"] = round(max(0, r["prec"] - prev["prec"]), 2)
        out.append(r); prev = r
    b = f"{y}-10-30" if today.isoformat() > f"{y}-10-30" else f"{y}-10-01"
    data = get("https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?stationTriplets=" + h["snotel"] +
               f"&elements=WTEQ,SNWD,PREC,TOBS&duration=HOURLY&beginDate={b}%2000:00&endDate={today}%2023:00")[0]["data"]
    g = snow24.gains(data, raw); best = snow24.by_day(g); end = max(g)                     # most in any 24 hours, snow24.py
    rows = {r["d"]: r for r in out}
    for d, v in best.items():
        if end >= dt.datetime(d.year, d.month, d.day, 23): rows.setdefault(d.isoformat(), {"d": d.isoformat(), "depth": None})["new"] = v
    nov = dt.datetime(y, 11, 1); H = dt.timedelta(hours=24)
    spells = [{"a": (t - H).isoformat(), "b": t.isoformat(), "in": v} for t, v in snow24.storms({t: v for t, v in g.items() if t >= nov}, 2)]
    temp = [v["value"] for e in data if e["stationElement"]["elementCode"] == "TOBS" for v in e["values"] if v.get("value") is not None and -45 < v["value"] < 75]
    return [rows[k] for k in sorted(rows)], spells, temp[-1] if temp else None

def frozen(c): return min(1, max(0, (2.5 - c) / 2))      # all snow at 0.5 C and colder, all rain at 2.5 C and warmer

def snowfall(h, mm, c):
    f = c * 9 / 5 + 32
    return mm / 25.4 * frozen(c) * next(r for t, r in h["fluff"] if f <= t)

def logistic(w, x): return 1 / (1 + math.exp(-(w[0] + sum(a * b for a, b in zip(w[1:], x)))))

def upper_temp(h):
    """{hour: temperature near 10,000 ft (700 mb), C}, averaged over the GFS runs, the same model the rule was tested on. {} if it doesn't answer."""
    try:
        r = get(f"https://ensemble-api.open-meteo.com/v1/ensemble?latitude={h['lat']}&longitude={h['lon']}&elevation={h['elev_m']}"
                f"&hourly=temperature_700hPa&models=gfs05&forecast_days=16&timezone={h['tz']}")["hourly"]
    except RuntimeError as e: print("upper temperature:", e, file=sys.stderr); return {}
    out = {}
    for i, t in enumerate(r["time"]):
        v = [r[k][i] for k in r if k.startswith("temperature") and r[k][i] is not None]
        if v: out[t] = st.mean(v)
    return out

def forecast(h, today):
    """Odds come from rules tested in backtest/: average water across the models, scaled to the station, plus temperature aloft -> chance of 3, 6, 12 in.
    Days 0-9 for 3 and 6 in use water and temperature (temp_rule.py). The rest, or everything if the temperature is missing, uses water alone (odds.py).
    "raw" is the plain share of model runs that get there, kept for grading only."""
    days = [(today + dt.timedelta(n)).isoformat() for n in range(16)]; per, water, liquid = {}, {}, {}; wet = h["wet"]; W = h["odds"]
    for m in MODELS:
        try:
            H = get(f"https://ensemble-api.open-meteo.com/v1/ensemble?latitude={h['lat']}&longitude={h['lon']}&elevation={h['elev_m']}"
                    f"&hourly=precipitation,temperature_2m&models={m}&forecast_days=16&timezone={h['tz']}")["hourly"]
        except RuntimeError as e: print("forecast:", e, file=sys.stderr); continue
        mem = []; idx = {}; wsum, wall, wn = [0.0] * len(H["time"]), [0.0] * len(H["time"]), [0] * len(H["time"])
        for i, hr in enumerate(H["time"]): idx.setdefault(hr[:10], []).append(i)
        for k in H:
            if not k.startswith("precipitation"): continue
            t = H.get(k.replace("precipitation", "temperature_2m")); tot, n, cum = {}, {}, [0.0]
            for i, (hr, p) in enumerate(zip(H["time"], H[k])):
                miss = p is None or not t or t[i] is None; s = 0 if miss else snowfall(h, p * wet[m], t[i]); cum.append(cum[-1] + s)
                if not miss:
                    d = hr[:10]; tot[d] = tot.get(d, 0) + s; n[d] = n.get(d, 0) + 1; wsum[i] += p * wet[m] / 25.4 * frozen(t[i]); wall[i] += p * wet[m] / 25.4; wn[i] += 1
            good = [d in idx and n.get(d, 0) >= 20 for d in days]
            def peak(d):                               # most in any 24 hours ending that day
                return max(cum[e] - cum[max(0, e - 24)] for e in range(idx[d][0] + 1, idx[d][-1] + 2))
            mem.append({"day": [tot[d] if g else None for d, g in zip(days, good)], "max": [peak(d) if g else None for d, g in zip(days, good)]})
        if mem:
            per[m] = mem
            for i, hr in enumerate(H["time"]):
                if wn[i]: water.setdefault(hr, []).append(wsum[i] / wn[i]); liquid.setdefault(hr, []).append(wall[i] / wn[i])
    if not per: return None
    first = dt.datetime.fromisoformat(days[0]); cum = [0.0]
    hrs = [(first + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(384)]; T7 = upper_temp(h); air = [T7.get(x) for x in hrs]
    for x in hrs: v = water.get(x); cum.append(cum[-1] + (st.mean(v) if v else 0))
    liq = [st.mean(liquid[x]) if x in liquid else 0 for x in hrs]; W7 = W["temp"]
    def aloft(a, b):                                   # sqrt of the water in hours a..b-1 and the temperature while it falls, as the rule wants them
        if any(x is None for x in air[a:b]): return None
        q = [x + .002 / 6 for x in liq[a:b]]; t = (sum(x * y for x, y in zip(q, air[a:b])) / sum(q) + 8) / 5
        return math.sqrt(sum(liq[a:b])), min(W7["range"][1], max(W7["range"][0], t))
    out = []
    for i, d in enumerate(days):
        v, w = ({m: [x[f][i] for x in mem if x[f][i] is not None] for m, mem in per.items()} for f in ("day", "max")); v = {m: x for m, x in v.items() if x}
        if not v: continue
        x = math.sqrt(max(cum[e] - cum[max(0, e - 24)] for e in (24 * i + 6, 24 * i + 12, 24 * i + 18, 24 * i + 24))); k = min(i, 14) / 10
        allv = sorted(x for y in v.values() for x in y)
        p = {str(L): round(min(W["cap"][str(L)][min(i, 14)], logistic(W["day"][str(L)], (x, k, x * k))), 3) for L in LEVELS}; before = dict(p)
        z = i <= 9 and aloft(*max(((max(0, e - 24), e) for e in (24 * i + 6, 24 * i + 12, 24 * i + 18, 24 * i + 24)), key=lambda w: sum(liq[w[0]:w[1]])))
        if z:
            q, t = z
            for L in ("3", "6"): p[L] = round(min(W7["cap"][L][i], logistic(W7["day"][L], (q, k, q * k, t, t * t, q * t, q * t * t))), 3)
            p["12"] = min(p["12"], p["6"])
        out.append({"d": d, "p": p, "before": before,
                    "raw": {str(L): round(st.mean(sum(a >= L for a in q) / len(q) for q in w.values() if q), 3) for L in LEVELS},
                    "mean": round(st.mean(st.mean(q) for q in v.values()), 1) + 0.0,
                    "lo": round(allv[int(.1 * len(allv))], 1) + 0.0, "hi": round(allv[int(.9 * len(allv))], 1) + 0.0,
                    "models": {MODELS[m]: round(st.mean(q), 1) + 0.0 for m, q in v.items()}})
    spans = [{"from": a, "to": b, "p": round(logistic(W["span"][j], (math.sqrt(cum[24 * b] - cum[24 * a]),)), 3), "normal": h["normal_spans"][j]} for j, (a, b) in enumerate(SPANS)]
    for j, w in enumerate(W7["span"]):
        z = aloft(24 * SPANS[j][0], 24 * SPANS[j][1])
        if z: q, t = z; spans[j]["p"] = round(logistic(w, (q, t, t * t, q * t, q * t * t)), 3)
    def total(a, b):                                   # snow over days a..b-1: 1 run in 10 below, middle, 1 in 10 above
        q = sorted(sum(x["day"][a:b]) for mem in per.values() for x in mem if None not in x["day"][a:b])
        return [round(q[int(f * len(q))], 1) + 0.0 for f in (.1, .5, .9)] if q else None
    return {"days": out, "spans": spans, "members": sum(len(x) for x in per.values()), "used": [MODELS[m] for m in per], "next3": total(1, 4), "tomorrow": total(1, 2)}

def hrrr(h, today):
    """HRRR, NOAA's 2-mile model, for tomorrow only: it runs about two days out. None when it doesn't reach the end of tomorrow yet."""
    r = get(f"https://api.open-meteo.com/v1/forecast?latitude={h['lat']}&longitude={h['lon']}&elevation={h['elev_m']}"
            f"&hourly=precipitation,temperature_2m&models=ncep_hrrr_conus&forecast_days=3&timezone={h['tz']}")["hourly"]
    d = (today + dt.timedelta(1)).isoformat(); q = [(p, t) for hr, p, t in zip(r["time"], r["precipitation"], r["temperature_2m"]) if hr[:10] == d and None not in (p, t)]
    return round(sum(snowfall(h, p, t) for p, t in q), 1) if len(q) >= 23 else None

def noaa_dates(s):
    """'DEC 28, 2026 - JAN 01, 2027' or 'DEC 27 - 31 2026' -> two dates."""
    m = re.match(r"([A-Z]{3})[A-Z]* (\d+)(?:, (\d{4}))? - (?:([A-Z]{3})[A-Z]* )?(\d+),? (\d{4})", s.strip()); y = int(m[6]); d = lambda mon, day, yr: dt.datetime.strptime(f"{mon} {day} {yr}", "%b %d %Y").date()
    b = d(m[4] or m[1], m[5], y); a = d(m[1], m[2], m[3] or y); return (a if a <= b else a.replace(year=y - 1)), b

def noaa_parse(texts, today, row="IDAHO", state="Idaho"):
    """texts: newest first, (kind, issued date, text). The state's line in the 6-10 and 8-14 day outlooks, and the strongest heavy-snow risk naming that part of the West. Old ones are dropped."""
    out = {"rows": [], "risk": None}
    for kind, day, t in texts:
        if (today - day).days > 3: continue
        if kind == "FXUS06" and not out["rows"]:
            when, idaho = re.findall(r"DAY OUTLOOK FOR ([A-Z].*)", t), re.findall(rf"(?<!\S){row}\s+([ANB])\s+([ANB])\b", t)
            sure = re.findall(r"CONFIDENCE\s+FOR\s+THE\s+\S+\s+DAY\s+PERIOD:[^,]*,\s*([1-5])\s+(?:out|on\s+a\s+scale)", t)      # the forecaster's own 1 to 5, for the whole country
            if len(when) == len(idaho) == 2:
                for w, (temp, wet), c in zip(when, idaho, sure if len(sure) == 2 else (None, None)):
                    a, b = noaa_dates(w)
                    if b >= today: out["rows"].append({"from": a.isoformat(), "to": b.isoformat(), "temp": temp, "wet": wet, "sure": int(c) if c else None})
        if kind == "FXUS21" and out["risk"] is None:
            m = re.search(r"HAZARDS\s*\n(.*?)DETAILED", t, re.S)
            if not m: continue
            L = [re.sub(r"\s+", " ", x).strip() for x in re.split(r"\n\s*\n", m[1])]; out["risk"] = ""
            west = lambda x: re.search(rf"{state}|Intermountain|Interior West|Rockies", re.sub(r"(?:Southern|Central|Southern and Central|Central and Southern) Rockies", "", x) if "Northern" not in x else x)
            for lev in ("High", "Moderate", "Slight"):
                q = [x for x in L if x.startswith(lev + " risk") and re.search(r"\bsnow\b", x) and west(x)]
                if q: out["risk"] = {"level": lev, "text": re.sub(r"(?:, (?:Sun|Mon|Tue|Wed|Thu|Fri|Sat)(?:-(?:Sun|Mon|Tue|Wed|Thu|Fri|Sat))?)+(?=, )", "", q[0])}; break
    return {**out, "risk": out["risk"] or None} if out["rows"] or out["risk"] else None

@functools.lru_cache(None)      # one outlook per state
def noaa(today, row, state):
    """NOAA's Climate Prediction Center outlooks for the state, from the Weather Service's text feed. Shown beside the odds, never mixed in."""
    L = sorted((x for x in get("https://api.weather.gov/products/types/PMD")["@graph"] if x["wmoCollectiveId"] in ("FXUS06", "FXUS21")), key=lambda x: x["issuanceTime"], reverse=True); o = {"rows": [], "risk": None}; T = []
    for kind in ("FXUS06", "FXUS21"):
        for x in [x for x in L if x["wmoCollectiveId"] == kind][:4]:       # other bulletins share the code, so look past a few
            T.append((kind, dt.date.fromisoformat(x["issuanceTime"][:10]), get("https://api.weather.gov/products/" + x["id"])["productText"]))
            if re.search(r"IDAHO\s+[ANB]" if kind == "FXUS06" else r"HAZARDS\s*\n", T[-1][2]): break
    o = noaa_parse(T, today, row, state)
    if o: verify.keep_noaa(today, o, state)
    return o

N, Q = r"(\d+(?:\.\d+)?)", r"\s*[\"\u201d\u2033]"
RESORT = {      # what each resort's page says, in the order it prints it
    "bogus": (rf"Season Total (?P<season>{N}){Q}.*?Total Depth (?P<depth>{N}){Q}.*?24H (?P<h24>{N}){Q}.*?Last 7 Days (?P<d7>{N}){Q}.*?Last update: (?P<at>[A-Z][a-z]+ \d+)[a-z]*, (?P<clock>\d+:\d\d [AP]M)", "%B %d"),
    "brundage": (rf"Last Updated (?P<at>\d+/\d+)/\d+ (?P<clock>\d+:\d\d ?[AP]M).*?Base \([\d,]+'\) 24 Hours: (?P<h24>{N}){Q}.*?1 Week: (?P<d7>{N}){Q} Lakeview \([\d,]+'\) 24 Hours: (?P<up24>{N}){Q}.*?Snow Depths Base: (?P<depth>{N}){Q}.*?Season Snowfall \(Base\): (?P<season>{N}){Q}", "%m/%d"),
    "sunvalley": (rf"Last Updated: (?P<at>[A-Z][a-z]+ \d+), (?P<clock>\d+:\d\d [AP]M) MT Bald Mountain Dollar Mountain Snow Report Overnight {N}{Q} Base (?P<depth>{N}){Q} 24 hours (?P<h24>{N}){Q} Season (?P<season>{N}){Q} 7 days (?P<d7>{N}){Q}", "%b %d")}

def resort_parse(slug, page, today):
    """The resort's own snow report. Raises if the page's wording changed; None if the report is over a day old."""
    x = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", page); x = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))); pat, fmt = RESORT[slug]; m = re.search(pat, x)
    if not m: raise ValueError("snow report wording changed")
    at = dt.datetime.strptime(f"{m['at']} {today.year} {m['clock'].replace(' ', '')}", fmt + " %Y %I:%M%p")
    if at.date() > today + dt.timedelta(1): at = at.replace(year=today.year - 1)       # a December report read in January
    o = {k: float(v) for k, v in m.groupdict().items() if k not in ("at", "clock")}
    if o["h24"] > 60 or o["h24"] > o["d7"] + 1 or o["depth"] > 300: raise ValueError(f"snow report looks wrong: {o}")
    return {"at": at.isoformat(timespec="minutes"), **o} if (today - at.date()).days <= 1 else None

def spread(fc, nw, hi, today):
    """Does the Weather Service land inside the range of our model runs? Compares tomorrow and the two days after."""
    k = [(today + dt.timedelta(n)).isoformat() for n in (1, 2, 3)]; r = fc["next3"]; n = round(sum(nw["snow"][d] for d in k), 1) if nw and all(d in nw["snow"] for d in k) else None
    flag = None
    if n is not None and r: flag = "nws-high" if n > r[2] + 1 else "nws-low" if n < r[0] - 1 else "spread-wide" if r[2] - r[0] >= 8 else "aligned"
    return {"range3": r, "nws3": n, "tomorrow": {"range": fc["tomorrow"], "nws": nw["snow"].get(k[0]) if nw else None, "hrrr": hi}, "flag": flag}

def nws(h):
    p = get(f"https://api.weather.gov/points/{h['lat']},{h['lon']}")["properties"]
    g = get(p["forecastGridData"])["properties"]; z = ZoneInfo(h["tz"]); snow, lvl = {}, {}
    for v in g["snowfallAmount"]["values"]:
        t = dt.datetime.fromisoformat(v["validTime"].split("/")[0]).astimezone(z).date().isoformat()
        snow[t] = snow.get(t, 0) + (v["value"] or 0) / 25.4
    for v in g["snowLevel"]["values"]:
        if v["value"] is None: continue
        t = dt.datetime.fromisoformat(v["validTime"].split("/")[0]).astimezone(z).date().isoformat()
        lvl.setdefault(t, []).append(v["value"] * 3.28084)
    per = get(p["forecast"])["properties"]["periods"][:4]
    return {"snow": {k: round(v, 1) for k, v in snow.items()}, "level": {k: round(max(v), -2) for k, v in lvl.items()},
            "text": [{"name": x["name"], "text": x["detailedForecast"]} for x in per]}

def buoy(h, snow):
    b = h["buoy"]; hourly = {}
    for ln in get(f"https://www.ndbc.noaa.gov/data/realtime2/{b['id']}.txt", raw=True).splitlines():
        f = ln.split()
        if ln.startswith("#") or len(f) < 9 or f[8] == "MM": continue
        hourly.setdefault(dt.datetime(*map(int, f[:4])), []).append(float(f[8]) * 3.28084)
    hourly = {k: st.median(v) for k, v in hourly.items()}; H = dt.timedelta(hours=1); day = {}
    for t in hourly:                                    # 3-hour median, then the day's peak, as in backtest.py
        day.setdefault(t.date(), []).append(st.median([hourly[u] for u in (t - H, t, t + H) if u in hourly]))
    peak = {d: max(v) for d, v in day.items() if len(v) >= 6}; pops, last = [], None
    gain = {r["d"]: r.get("new") for r in snow}
    for d in sorted(peak):
        prior = [peak[d - dt.timedelta(n)] for n in range(1, 5) if d - dt.timedelta(n) in peak]
        if len(prior) >= 2 and peak[d] >= b["pop_ft"] and min(prior) <= b["drop"] * b["pop_ft"] and (last is None or (d - last).days >= 4):
            last = d; w = b["windows"][-1]; span = [(d + dt.timedelta(n)).isoformat() for n in range(w["from"], w["to"] + 1)]
            best = max((gain[x] for x in span if gain.get(x) is not None), default=None)
            pops.append({"d": d.isoformat(), "ft": round(peak[d], 1), "from": span[0], "to": span[-1], "best": best,
                         "done": gain.get(span[-1]) is not None})
    now = max(hourly)
    return {"days": [{"d": d.isoformat(), "ft": round(peak[d], 1)} for d in sorted(peak)], "pops": pops,
            "now": round(hourly[now], 1), "at": now.isoformat() + "Z"}

def daily(bid):
    """45 days from one buoy: {day: peak feet}, {day: lowest hPa}. A day still under way uses the last 24 hours."""
    wave, pres = {}, {}
    for ln in get(f"https://www.ndbc.noaa.gov/data/realtime2/{bid}.txt", raw=True).splitlines():
        f = ln.split()
        if ln.startswith("#") or len(f) < 13: continue
        t = dt.datetime(*map(int, f[:4]))
        if f[8] != "MM": wave.setdefault(t, []).append(float(f[8]) * 3.28084)
        if f[12] != "MM" and 940 < float(f[12]) < 1060: pres[t] = min(pres.get(t, 9999), float(f[12]))
    H = dt.timedelta(hours=1); wave = {k: st.median(v) for k, v in wave.items()}
    wave = {t: st.median([wave[u] for u in (t - H, t, t + H) if u in wave]) for t in wave}
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None); W, P = {}, {}
    for src, dst, pick in ((wave, W, max), (pres, P, min)):
        for d in {t.date() for t in src}:
            v = [x for t, x in src.items() if (t.date() == d if d < now.date() else now - 24 * H <= t <= now)]
            if len(v) >= 6: dst[d] = pick(v)
    return W, P

def trial(c, W, P, last, temp):
    """The coast rule plus pressure trend, wind and the station's temperature (backtest/gated.py). Shown beside the old rule, not in place of it."""
    t = c["trial"]; now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None); q = {"tend": {}, "u": {}, "v": {}}; H = dt.timedelta(hours=24)
    end = min(now, dt.datetime(last.year, last.month, last.day) + H); move = []
    for b in c["ids"]:
        try: L = get(f"https://www.ndbc.noaa.gov/data/realtime2/{b}.txt", raw=True).splitlines()
        except RuntimeError: continue
        p, old, u, v = [], [], [], []
        for ln in L:
            f = ln.split()
            if ln.startswith("#") or len(f) < 13: continue
            at = dt.datetime(*map(int, f[:5]))
            if not end - 2 * H < at <= end: continue
            new = at > end - H
            if f[12] != "MM": (p if new else old).append(float(f[12]))
            if new and "MM" not in f[5:7]: r = math.radians(float(f[5])); u.append(-float(f[6]) * math.sin(r)); v.append(-float(f[6]) * math.cos(r))
        if len(p) >= 6 and len(old) >= 6: x = st.mean(p) - st.mean(old); move.append(x); q["tend"][b] = (x - t["tend"][b][0]) / t["tend"][b][1]
        if len(u) >= 6: q["u"][b] = (st.mean(u) - t["u"][b][0]) / t["u"][b][1]; q["v"][b] = (st.mean(v) - t["v"][b][0]) / t["v"][b][1]
    if temp is None or min(map(len, q.values())) < 2: return None
    z = [st.mean((s[b][last] - ref[b][0]) / ref[b][1] for b in s if last in s[b]) for s, ref in ((W, c["wave"]), (P, c["pres"]))]
    x = z + [st.mean(q[k].values()) for k in ("tend", "u", "v")] + [(temp - t["t"][0]) / t["t"][1]]
    return {"p": round(logistic(t["w"], x), 3), "temp": round(temp), "falling": st.mean(move) < 0}

def coast(h, snow, temp):
    """Oregon/Washington buoys -> odds of a powder day in the next 1-3 days (backtest/nearterm.py)."""
    c = json.loads((ROOT / h["coast"]).read_text()); W, P, bad = {}, {}, []
    for b in c["ids"]:
        try: W[b], P[b] = daily(b)
        except Exception as e: print("coast:", e, file=sys.stderr); bad.append(b)
    def z(src, ref, d):
        v = [(s[d] - ref[b][0]) / ref[b][1] for b, s in src.items() if d in s]
        return st.mean(v) if len(v) >= 2 else None
    rows, gain = [], {r["d"]: r.get("new") for r in snow}
    for d in sorted({d for s in W.values() for d in s}):
        a, b = z(W, c["wave"], d), z(P, c["pres"], d)
        if a is None or b is None: continue
        p = {k: round(1 / (1 + math.exp(-(w[0] + w[1] * a + w[2] * b))), 3) for k, w in (("6", c["w6"]), ("3", c["w3"]))}
        rows.append({"d": d.isoformat(), "p": p, "new": gain.get(d.isoformat())})
    last = max(d for s in W.values() for d in s)
    if not rows or rows[-1]["d"] != last.isoformat(): raise RuntimeError("fewer than two coast buoys reporting")
    now = [{"id": b, "ft": round(W[b][last], 1), "ft0": round(c["wave"][b][0], 1), "hpa": round(P[b][last]), "hpa0": round(c["pres"][b][0])}
           for b in c["ids"] if last in W.get(b, {}) and last in P.get(b, {})]
    return {"rows": rows, "now": now, "normal": {"6": c["normal6"], "3": c["normal3"]}, "low": c["low"], "high": c["high"], "trial": trial(c, W, P, last, temp)}

def score(h, today, fc, snow):
    """Keep the first forecast of each day, then grade the 3-days-ahead call against the station."""
    f = ROOT / "log" / f"{h['slug']}-24h.json"; log = json.loads(f.read_text()) if f.exists() else {}
    if fc: log.setdefault(today.isoformat(), {x["d"]: [x["p"]["6"], x["mean"]] for x in fc["days"]})
    f.write_text(json.dumps(log, separators=(",", ":"), sort_keys=True).replace('},"', '},\n"') + "\n")
    rows = []
    for r in snow:
        if r.get("new") is None: continue
        c = log.get((dt.date.fromisoformat(r["d"]) - dt.timedelta(3)).isoformat(), {}).get(r["d"])
        if c: rows.append({"d": r["d"], "p": c[0], "mean": c[1], "new": r["new"]})
    return {"since": min(log) if log else None, "rows": rows}

def last_station(path, today):
    """The station readings already on the page, if under a week old, for when USDA doesn't answer."""
    try: o = json.JSONDecoder().raw_decode(path.read_text().split("const D=", 1)[1])[0]
    except (OSError, IndexError, ValueError): return [], None
    ok = o.get("snow") and (today - dt.date.fromisoformat(o["snow"][-1]["d"])).days < 7
    return (o["snow"], o["season"]) if ok else ([], None)

COAST_USED = "The coast watch uses five buoys off Oregon and Washington. High waves and low pressure there mean a storm is coming ashore, and __SHORT__ is often next. Its rule was set on winters through 2014-15 and then checked on the 11 winters after that."
COAST_NOT = "The other hills also get a coast watch from five buoys off Oregon and Washington. We tested it for __SHORT__ and it was barely better than a coin flip this far inland, so it’s left off here."

def main():
    tpl = (ROOT / "template.html").read_text(); ok = False; hills = json.loads((ROOT / "hills.json").read_text())
    page_of = lambda i, h: "index.html" if i == 0 else h["slug"] + ".html"
    for i, h in enumerate(hills):
        today = dt.datetime.now(ZoneInfo(h["tz"])).date(); D = {"hill": h, "today": today.isoformat(), "missing": []}
        def part(name, fn, empty=None):
            try: return fn()
            except Exception as e:
                print(f"{h['slug']} {name}: {e!r}", file=sys.stderr); D["missing"].append(name); return empty
        snow, spells, temp = part("snow station", lambda: station(h, today), ([], [], None)); old = None
        if not snow: snow, old = last_station(ROOT / page_of(i, h), today)
        D["fc"] = part("forecast models", lambda: forecast(h, today))
        if not D["fc"]: print(h["slug"], "no forecast, page left as it was", file=sys.stderr); continue
        D["nws"] = part("National Weather Service", lambda: nws(h)); D["buoy"] = part("buoy", lambda: buoy(h, snow))
        D["noaa"] = part("NOAA outlook", lambda: noaa(today, *h["noaa"][:2]))
        D["resort"] = part("resort snow report", lambda: resort_parse(h["slug"], get(h["report"], raw=True), today)) if h["slug"] in RESORT else None      # Bridger Bowl's terms don't allow scripts, so its page only links to the report
        if h.get("coast") and (today.month >= 11 or (today.month, today.day) <= (4, 12)):   # tested Nov 1 - Apr 12 only
            D["coast"] = part("coast buoys", lambda: coast(h, snow, temp))
        hi = part("HRRR", lambda: hrrr(h, today)); D["spread"] = spread(D["fc"], D["nws"], hi, today)
        D["was"] = verify.yesterday(h, today, D["fc"])
        D["score"] = score(h, today, D["fc"], snow); verify.keep(h, today, D, snow); D["grade"] = part("grades", lambda: verify.grade(h["slug"])); D["trust"] = part("grades", lambda: verify.trust(h["slug"])); D["snow"] = snow[-45:]
        D["versus"] = part("resort log", lambda: verify.versus(h["slug"], D["resort"]), [])
        D["season"] = {"powder": sum(s["in"] >= h["powder_in"] for s in spells), "spells": spells[:6]} if not old else old
        D["built"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
        D["hills"] = [{"name": x["name"], "url": "./" if j == 0 else page_of(j, x), "here": x is h} for j, x in enumerate(hills)]
        blob = json.dumps(D, separators=(",", ":")).replace("<", "\\u003c")
        page = tpl.replace("__COAST__", COAST_USED if h.get("coast") else COAST_NOT).replace("__HILL__", h["name"]).replace("__SHORT__", h["short"]).replace("__SNOWIEST__", h["snowiest"]).replace("__REPORT__", h["report"]).replace("__STATE__", h["place"].split(", ")[1]).replace("__AREA__", h["noaa"][2]).replace("__TESTED__", h.get("tested", "six")).replace("__SKILL__", h.get("skill", "clearly through day 7 and slightly through day 12")).replace("__WINTERS__", str(h["winters"])).replace("__FEET__", f"{h['snotel_ft']:,}").replace("__STATION__", h["station"].split(" station")[0]).replace("/*DATA*/null", blob)
        (ROOT / page_of(i, h)).write_text(page); ok = True; print(h["slug"], "ok", "missing:", D["missing"] or "none")
    sys.exit(0 if ok else 1)

if __name__ == "__main__": main()
