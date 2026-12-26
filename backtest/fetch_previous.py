"""Past forecasts 1 to 7 days ahead for the page's four models, from Open-Meteo's Previous Runs API -> data/previous_<model>.json
Hourly water in mm by valid time (Pacific Standard), one column per day of lead. These are each model's single main run, not its ensemble.
Records start: GEM and GFS January 2024, ECMWF about March 2024, AIFS some time in 2025.
The free service has a daily limit. This paces itself, keeps what it has, and stops at the first "limit" answer: run it again after midnight UTC."""
import json, pathlib, sys, time, urllib.error, urllib.request
D = pathlib.Path(__file__).parent / "data"
HILLS = {"978": (43.764, -116.098, 1942), "370": (45.005, -116.155, 1914), "450": (43.66, -114.40, 2557), "365": (45.817, -110.897, 2246)}
MODELS = ("gfs_seamless", "ecmwf_ifs025", "gem_seamless", "ecmwf_aifs025_single")
SPANS = (("2024-01-20", "2024-04-15"), ("2024-11-01", "2025-04-15"), ("2025-11-01", "2026-04-15"), ("2026-11-01", "2026-12-21"))
COLS = [f"precipitation_previous_day{n}" for n in range(1, 8)]

for m in MODELS:
    f = D / f"previous_{m}.json"; out = json.loads(f.read_text()) if f.exists() else {}
    for h, (la, lo, el) in HILLS.items():
        for a, b in SPANS:
            key = f"{h}|{a}"
            if key in out: continue
            u = (f"https://previous-runs-api.open-meteo.com/v1/forecast?latitude={la}&longitude={lo}&elevation={el}&timezone=Etc%2FGMT%2B8"
                 f"&start_date={a}&end_date={b}&models={m}&hourly=" + ",".join(COLS))
            try:
                r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "snow-research/0.1"}), timeout=90))["hourly"]
            except urllib.error.HTTPError as e:
                print(m, key, e.code, e.read()[:200].decode()); sys.exit(1)
            out[key] = r; f.write_text(json.dumps(out)); print(m, key, len(r["time"]), "hours, filled by lead", [sum(v is not None for v in r[c]) for c in COLS], flush=True); time.sleep(1.5)
