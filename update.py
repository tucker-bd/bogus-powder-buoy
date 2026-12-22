"""Fetch forecasts, buoy and snow station data for each hill in hills.json and write one self-contained page per hill.
Standard library only. Run: python3 update.py"""
import datetime as dt, functools, json, math, pathlib, statistics as st, sys, urllib.request
from zoneinfo import ZoneInfo
import snow24

ROOT = pathlib.Path(__file__).parent
MODELS = {"gfs05": ("GFS (US)", "gfs_seamless"), "ecmwf_ifs025": ("ECMWF (Europe)", "ecmwf_ifs025"), "gem_global": ("GEM (Canada)", "gem_seamless")}
LEVELS = (3, 6, 12)
SPANS = ((0, 3), (3, 10), (10, 16))

@functools.lru_cache(None)      # hills share the same buoys
def get(url, raw=False):
    err = None
    for _ in range(3):
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "powder-page/1.0"}), timeout=60).read()
            return b.decode() if raw else json.loads(b)
        except Exception as e: err = e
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
               f"&elements=WTEQ,SNWD,PREC&duration=HOURLY&beginDate={b}%2000:00&endDate={today}%2023:00")[0]["data"]
    g = snow24.gains(data, raw); best = snow24.by_day(g); end = max(g)                     # most in any 24 hours, snow24.py
    rows = {r["d"]: r for r in out}
    for d, v in best.items():
        if end >= dt.datetime(d.year, d.month, d.day, 23): rows.setdefault(d.isoformat(), {"d": d.isoformat(), "depth": None})["new"] = v
    nov = dt.datetime(y, 11, 1); H = dt.timedelta(hours=24)
    spells = [{"a": (t - H).isoformat(), "b": t.isoformat(), "in": v} for t, v in snow24.storms({t: v for t, v in g.items() if t >= nov}, 2)]
    return [rows[k] for k in sorted(rows)], spells

def wetness(h, snow):
    """Gauge/model precipitation over the last ~90 days, so dry-running models are scaled to the hill."""
    gauge = {r["d"]: r["wet"] for r in snow if "wet" in r}; out = {}
    for m, (_, det) in MODELS.items():
        out[m] = h["wet_default"][m]
        try:
            r = get(f"https://api.open-meteo.com/v1/forecast?latitude={h['lat']}&longitude={h['lon']}&elevation={h['elev_m']}"
                    f"&daily=precipitation_sum&models={det}&past_days=92&forecast_days=1&timezone={h['tz']}")["daily"]
            p = [(v / 25.4, gauge[d]) for d, v in zip(r["time"], r["precipitation_sum"]) if v is not None and d in gauge]
            a, b = sum(x for x, _ in p), sum(x for _, x in p)
            if a >= 3 and b >= 3: out[m] = round(min(1.7, max(.7, b / a)), 2)
        except RuntimeError as e: print("wetness:", e, file=sys.stderr)
    return out

def snowfall(h, mm, c):
    f = c * 9 / 5 + 32
    frozen = min(1, max(0, (2.5 - c) / 2))             # all snow at 0.5 C and colder, all rain at 2.5 C and warmer
    return mm / 25.4 * frozen * next(r for t, r in h["fluff"] if f <= t)

def forecast(h, today, wet):
    days = [(today + dt.timedelta(n)).isoformat() for n in range(16)]; per = {}
    for m in MODELS:
        try:
            H = get(f"https://ensemble-api.open-meteo.com/v1/ensemble?latitude={h['lat']}&longitude={h['lon']}&elevation={h['elev_m']}"
                    f"&hourly=precipitation,temperature_2m&models={m}&forecast_days=16&timezone={h['tz']}")["hourly"]
        except RuntimeError as e: print("forecast:", e, file=sys.stderr); continue
        mem = []; idx = {}
        for i, hr in enumerate(H["time"]): idx.setdefault(hr[:10], []).append(i)
        for k in H:
            if not k.startswith("precipitation"): continue
            t = H.get(k.replace("precipitation", "temperature_2m")); tot, n, cum = {}, {}, [0.0]
            for i, (hr, p) in enumerate(zip(H["time"], H[k])):
                miss = p is None or not t or t[i] is None; s = 0 if miss else snowfall(h, p * wet[m], t[i]); cum.append(cum[-1] + s)
                if not miss: d = hr[:10]; tot[d] = tot.get(d, 0) + s; n[d] = n.get(d, 0) + 1
            good = [d in idx and n.get(d, 0) >= 20 for d in days]
            def peak(h0, i0, i1):                      # most in any 24 hours ending in hours i0..i1 and starting no earlier than h0
                return max(cum[e] - cum[max(h0, e - 24)] for e in range(i0 + 1, i1 + 2))
            mem.append({"day": [tot[d] if g else None for d, g in zip(days, good)],
                        "max": [peak(0, idx[d][0], idx[d][-1]) if g else None for d, g in zip(days, good)],
                        "span": [peak(idx[days[a]][0], idx[days[a]][0], max(idx[d][-1] for d, g in zip(days[a:b], good[a:b]) if g))
                                 if days[a] in idx and sum(good[a:b]) >= (b - a) * .6 and good[a] else None for a, b in SPANS]})
        if mem: per[m] = mem
    if not per: return None
    out = []
    for i, d in enumerate(days):
        v, w = ({m: [x[f][i] for x in mem if x[f][i] is not None] for m, mem in per.items()} for f in ("day", "max")); v = {m: x for m, x in v.items() if x}
        if not v: continue
        allv = sorted(x for y in v.values() for x in y)
        out.append({"d": d, "p": {str(L): round(st.mean(sum(a >= L for a in x) / len(x) for x in w.values() if x), 3) for L in LEVELS},
                    "mean": round(st.mean(st.mean(x) for x in v.values()), 1),
                    "lo": round(allv[int(.1 * len(allv))], 1), "hi": round(allv[int(.9 * len(allv))], 1),
                    "models": {MODELS[m][0]: round(st.mean(x), 1) for m, x in v.items()}})
    spans = []
    for j, (a, b) in enumerate(SPANS):                 # chance of at least one powder day in the span
        q = []
        for mem in per.values():
            full = [x["span"][j] for x in mem if x["span"][j] is not None]
            if full: q.append(sum(z >= h["powder_in"] for z in full) / len(full))
        spans.append({"from": a, "to": b, "p": round(st.mean(q), 3) if q else None, "normal": h["normal_spans"][j]})
    return {"days": out, "spans": spans, "members": sum(len(x) for x in per.values())}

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

def coast(h, snow):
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
    return {"rows": rows, "now": now, "normal": {"6": c["normal6"], "3": c["normal3"]}, "low": c["low"], "high": c["high"]}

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

def main():
    tpl = (ROOT / "template.html").read_text(); ok = False; hills = json.loads((ROOT / "hills.json").read_text())
    page_of = lambda i, h: "index.html" if i == 0 else h["slug"] + ".html"
    for i, h in enumerate(hills):
        today = dt.datetime.now(ZoneInfo(h["tz"])).date(); D = {"hill": h, "today": today.isoformat(), "missing": []}
        def part(name, fn, empty=None):
            try: return fn()
            except Exception as e:
                print(f"{h['slug']} {name}: {e!r}", file=sys.stderr); D["missing"].append(name); return empty
        snow, spells = part("snow station", lambda: station(h, today), ([], []))
        D["wet"] = wetness(h, snow); D["fc"] = part("forecast models", lambda: forecast(h, today, D["wet"]))
        if not D["fc"]: print(h["slug"], "no forecast, page left as it was", file=sys.stderr); continue
        D["nws"] = part("National Weather Service", lambda: nws(h)); D["buoy"] = part("buoy", lambda: buoy(h, snow))
        if h.get("coast") and (today.month >= 11 or (today.month, today.day) <= (4, 12)):   # tested Nov 1 - Apr 12 only
            D["coast"] = part("coast buoys", lambda: coast(h, snow))
        D["score"] = score(h, today, D["fc"], snow); D["snow"] = snow[-45:]
        D["season"] = {"powder": sum(s["in"] >= h["powder_in"] for s in spells), "spells": spells[:6]}
        D["built"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
        D["hills"] = [{"name": x["name"], "url": "./" if j == 0 else page_of(j, x), "here": x is h} for j, x in enumerate(hills)]
        blob = json.dumps(D, separators=(",", ":")).replace("<", "\\u003c")
        page = tpl.replace("__HILL__", h["name"]).replace("__SHORT__", h["short"]).replace("__WINTERS__", str(h["winters"])).replace("/*DATA*/null", blob)
        (ROOT / page_of(i, h)).write_text(page); ok = True; print(h["slug"], "ok", "missing:", D["missing"] or "none")
    sys.exit(0 if ok else 1)

if __name__ == "__main__": main()
