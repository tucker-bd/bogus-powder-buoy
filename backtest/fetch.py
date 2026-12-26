"""Download buoy and SNOTEL history into backtest/data (not committed)."""
import concurrent.futures as cf, datetime as dt, json, os, pathlib, urllib.error, urllib.request

D = pathlib.Path(__file__).parent / "data"
STATION = os.environ.get("STATION", "978")          # Idaho SNOTEL number: 978 Bogus Basin, 370 Brundage Reservoir, 450 Dollarhide Summit (Sun Valley), 365 Brackett Creek (Bridger Bowl, Montana)
TRIPLET = f"{STATION}:{'MT' if STATION in ('365', '929') else 'ID'}:SNTL"
BUOYS = ["51101", "51001", "51000", "46006", "46059", "46005", "46002", "46001", "46066", "46035",
         "51002", "51003", "51004", "46072", "46073", "46078", "46085", "46089", "46050", "46029", "46022", "46028",
         "46042", "46047", "46086"]
FIRST, NOW = 1999, dt.date.today()
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
N = "https://www.ndbc.noaa.gov/data"

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "snow-research/0.1"})
    for attempt in range(4):
        try:
            return urllib.request.urlopen(req, timeout=90).read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            err = e
        except Exception as e: err = e
    raise RuntimeError(f"{url}: {err}")

def job(j):
    url, name = j
    f = D / name
    if f.exists(): return name, "cached"
    b = get(url)
    if b is None: return name, "404"
    f.write_bytes(b); return name, "ok"

if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    jobs = []
    for b in BUOYS:
        for y in range(FIRST, NOW.year):
            jobs.append((f"{N}/historical/stdmet/{b}h{y}.txt.gz", f"{b}_{y}.txt.gz"))
        for i, m in enumerate(MONTHS[:NOW.month - 1], 1):
            c = "123456789abc"[i - 1]
            jobs.append((f"{N}/stdmet/{m}/{b}{c}{NOW.year}.txt.gz", f"{b}_{NOW.year}_{i:02d}.txt.gz"))
        jobs.append((f"{N}/realtime2/{b}.txt", f"{b}_realtime.txt"))
    missing = []
    with cf.ThreadPoolExecutor(6) as ex:
        for name, s in ex.map(job, jobs):
            if s == "404": missing.append(name)
    print(len(jobs), "files asked for;", len(missing), "not on the server:", " ".join(missing))
    u = (f"https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?stationTriplets={TRIPLET}"
         f"&elements=WTEQ,SNWD,PREC,TOBS&duration=DAILY&beginDate=1999-10-01&endDate={NOW}")
    (D / f"snotel_{STATION}.json").write_bytes(get(u))
