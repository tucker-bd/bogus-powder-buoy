"""Grades the page's own past forecasts against the snow station. Standard library only.
Run: python3 verify.py   (update.py also calls it) -> log/scores.json and log/scores.md
Kept per hill in log/: <hill>-full.json   first forecast of each day, frozen: tested odds, raw model share, Weather Service, HRRR, coast buoys
                       <hill>-obs.json    most new snow in any 24 hours ending each day, from the station
Optional: stakes/<hill>.csv with lines like 2026-12-26,7 (resort's 24-hour report) to measure how much lower the settling station reads."""
import csv, datetime as dt, hashlib, json, pathlib, statistics as st
ROOT = pathlib.Path(__file__).parent; LOG = ROOT / "log"; LEVELS = (3, 6, 12)
def load(p): return json.loads(p.read_text()) if p.exists() else {}
def dump(p, o): p.write_text("{\n" + ",\n".join(f"{json.dumps(k)}:{json.dumps(v, separators=(',', ':'))}" for k, v in sorted(o.items())) + "\n}\n")

def rule(h, fc):
    """Short code for how the odds were made: the rule, the scaling and which models answered."""
    return hashlib.sha256(json.dumps([h["odds"], h["wet"], h["snotel"], sorted(fc["used"])], sort_keys=True).encode()).hexdigest()[:10]

def yesterday(h, today, fc):
    """{day: [3, 6, 12 in odds]} from yesterday's first forecast. None if it was made another way, so a change in method never shows up as a change in the weather."""
    r = load(LOG / f"{h['slug']}-full.json").get((today - dt.timedelta(1)).isoformat())
    return {d: v[:3] for d, v in r["days"].items()} if r and r.get("rule") == rule(h, fc) else None

def keep_noaa(today, o, state):
    """First NOAA outlook of each day, one file per state, so it can be graded later."""
    f = LOG / ("noaa-outlook.json" if state == "Idaho" else f"noaa-outlook-{state.lower()}.json"); log = load(f)
    if today.isoformat() not in log: log[today.isoformat()] = o; dump(f, log)

def versus(slug, r):
    """Save the resort's report, then its first 24-hour number of each day beside the station's most in any 24 hours that day. For looking at, not for grading."""
    f = LOG / f"{slug}-resort.json"; log = load(f)
    if r and r["at"] not in log: log[r["at"]] = {k: v for k, v in r.items() if k != "at"}; dump(f, log)
    obs = load(LOG / f"{slug}-obs.json"); first = {}
    for at in sorted(log): first.setdefault(at[:10], log[at]["h24"])
    return [{"d": d, "resort": v, "station": obs.get(d)} for d, v in sorted(first.items())][-7:]

def keep(h, today, D, snow):
    f = LOG / f"{h['slug']}-full.json"; log = load(f); t = today.isoformat(); s = D.get("spread") or {}; c = D.get("coast")
    if t not in log:
        log[t] = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "days": {x["d"]: [*x["p"].values(), *x["raw"].values()] for x in D["fc"]["days"]},
                  "water_only_6in": {x["d"]: x["before"]["6"] for x in D["fc"]["days"]}, "models": D["fc"]["used"], "rule": rule(h, D["fc"]), "range3": s.get("range3"), "nws3": s.get("nws3"), "hrrr1": (s.get("tomorrow") or {}).get("hrrr"),
                  "coast": [c["rows"][-1]["p"]["6"], (c.get("trial") or {}).get("p")] if c else None}
        dump(f, log)
    f = LOG / f"{h['slug']}-obs.json"; obs = load(f); obs.update({r["d"]: r["new"] for r in snow if r.get("new") is not None}); dump(f, obs)

TRUST = (.1, .25, .4, .55)      # where the "Can you trust the odds?" groups split

def trust(slug):
    """This winter's said vs happened for 6 in, 1 to 7 days ahead: [[count, said, happened], ...]. None until 30 days and 5 powder days are graded.
    Counts only forecasts saved with a rule code, so none from before the current method."""
    log, obs = load(LOG / f"{slug}-full.json"), load(LOG / f"{slug}-obs.json"); date = dt.date.fromisoformat
    q = [(v[1], obs[d] >= 6, d) for i, r in log.items() if r.get("rule") for d, v in r["days"].items() if d in obs and 1 <= (date(d) - date(i)).days <= 7]
    if len({d for *_, d in q}) < 30 or len({d for _, y, d in q if y}) < 5: return None
    G = [[] for _ in range(len(TRUST) + 1)]
    for p, y, _ in q: G[sum(p >= t for t in TRUST)].append((p, y))
    return [[len(g), round(st.mean(p for p, _ in g), 4), round(st.mean(y for _, y in g), 4)] if g else [0, None, None] for g in G]

def brier(q): return round(st.mean((p - y) ** 2 for p, y in q), 4) if q else None

def grade(slug):
    log, obs = load(LOG / f"{slug}-full.json"), load(LOG / f"{slug}-obs.json"); date = dt.date.fromisoformat; out = {"since": min(log) if log else None, "levels": {}}
    rows = [((date(d) - date(i)).days, v, obs[d]) for i, r in log.items() for d, v in r["days"].items() if d in obs]
    for n, L in enumerate(LEVELS):
        out["levels"][str(L)] = {}
        for name, lo, hi in (("days 0-10", 0, 10), ("past day 10", 11, 15)):
            q = [(v[n], v[n + 3], float(o >= L)) for k, v, o in rows if lo <= k <= hi]
            if not q: continue
            base = st.mean(y for *_, y in q); b = {}
            for p, _, y in q: b.setdefault(min(int(p * 5), 4), []).append((p, y))
            out["levels"][str(L)][name] = {"n": len(q), "tested": brier([(p, y) for p, _, y in q]), "raw": brier([(r, y) for _, r, y in q]), "always average": round(base * (1 - base), 4),
                "buckets": [[f"{20 * k}-{20 * k + 20}%", len(z), round(st.mean(p for p, _ in z), 2), round(st.mean(y for _, y in z), 2)] for k, z in sorted(b.items())]}
    nws = [(r["nws3"], r["range3"][1], sum(obs[d] for d in w)) for i, r in log.items() if r["nws3"] is not None and r["range3"]
           for w in [[(date(i) + dt.timedelta(k)).isoformat() for k in (1, 2, 3)]] if all(d in obs for d in w)]
    if nws: out["three-day totals"] = {"n": len(nws), "NWS average miss": round(st.mean(abs(a - o) for a, _, o in nws), 1), "models average miss": round(st.mean(abs(m - o) for _, m, o in nws), 1),
                                       "note": "station side adds each day's best 24 hours, so a storm over midnight counts high"}
    c = [(r["coast"], float(max(obs[d] for d in w) >= 6)) for i, r in log.items() if r["coast"] and r["coast"][1] is not None
         for w in [[(date(i) + dt.timedelta(k)).isoformat() for k in (1, 2, 3)]] if all(d in obs for d in w)]
    if c:
        out["coast"] = {"n": len(c), "powder windows": int(sum(y for _, y in c))}
        for j, nm in ((0, "old rule"), (1, "trial rule")):
            on = [y for p, y in c if p[j] >= .25]; out["coast"][nm] = {"error": brier([(p[j], y) for p, y in c]), "watches (25% or more)": len(on), "came through": int(sum(on)), "false alarms": len(on) - int(sum(on))}
    f = ROOT / "stakes" / f"{slug}.csv"
    if f.exists():
        q = sorted(float(r[1]) - obs[r[0]] for r in csv.reader(f.open()) if len(r) >= 2 and r[0] in obs)
        if q: out["resort minus station"] = {"n": len(q), "average": round(st.mean(q), 1), "low/middle/high": [round(q[int(x * (len(q) - 1))], 1) for x in (.1, .5, .9)]}
    return out

if __name__ == "__main__":
    A = {h["slug"]: grade(h["slug"]) for h in json.loads((ROOT / "hills.json").read_text())}; (LOG / "scores.json").write_text(json.dumps(A, indent=1) + "\n")
    md = ["# How the forecasts are doing", "Error is the average squared miss: lower is better. Tested = the odds on the page. Raw = plain share of model runs."]
    for s, g in A.items():
        md += [f"\n## {s}, since {g['since']}", "| Snow | Range | Graded | Tested | Raw | Always average |", "|---|---|---|---|---|---|"]
        md += [f"| {L} in | {k} | {v['n']} | {v['tested']} | {v['raw']} | {v['always average']} |" for L, x in g["levels"].items() for k, v in x.items()]
        md += [f"\n{k}: `{json.dumps(g[k])}`" for k in ("three-day totals", "coast", "resort minus station") if k in g]
    (LOG / "scores.md").write_text("\n".join(md) + "\n"); print("\n".join(md))
