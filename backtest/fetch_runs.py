"""Past forecasts for the three hills, from Open-Meteo's public archive on AWS (no daily limit, no key).
  python3 fetch_runs.py runs <model>      each midnight-UTC run as issued, archive starts mid-September 2026  -> data/runs_<model>.json
  python3 fetch_runs.py stitched <model>  first hours of every run joined end to end, back to 2023-24         -> data/stitched_<model>.json
Water only, inches per gauge day (midnight to midnight Pacific Standard, the same day the USDA station uses).
Needs: pip install omfiles fsspec aiohttp pyproj"""
import collections, concurrent.futures as cf, datetime as dt, json, pathlib, re, sys, urllib.parse, urllib.request
import omfiles
from fsspec.implementations.http import HTTPFileSystem
from pyproj import CRS, Transformer
D = pathlib.Path(__file__).parent / "data"; B = "https://openmeteo.s3.amazonaws.com/"
HILLS = {"978": (43.764, -116.098), "370": (45.005, -116.155), "450": (43.66, -114.40), "365": (45.817, -110.897)}
GRID = {"ncep_nbm_conus": 2539.703, "ncep_hrrr_conus": 3000.0}; UTC = dt.timezone.utc

class Http(HTTPFileSystem):          # omfiles names the argument "path"
    async def _cat_file(self, path=None, start=None, end=None, url=None, **k): return await super()._cat_file(url or path, start=start, end=end, **k)
fs = Http(client_kwargs={"trust_env": True})
def rd(k):
    for i in range(4):
        try: return omfiles.OmFileReader.from_fsspec(fs, B + k)
        except Exception:
            if i == 3: raise
def get(k): return urllib.request.urlopen(B + k, timeout=60).read()
def keys(prefix):
    out, tok = [], None
    while True:
        q = {"list-type": 2, "prefix": prefix, **({"continuation-token": tok} if tok else {})}
        t = get("?" + urllib.parse.urlencode(q)).decode(); out += re.findall(r"<Key>([^<]+)</Key>", t)
        m = re.search(r"<NextContinuationToken>([^<]+)<", t); tok = m and m[1]
        if not tok: return out

def cells(model, ny, nx):
    """Grid cell nearest each hill. Rows run south to north, columns west to east."""
    if model in GRID:
        w = json.loads(get(f"data/{model}/static/meta.json"))["crs_wkt"]; c = CRS.from_wkt(w); g = Transformer.from_crs(c.geodetic_crs, c, always_xy=True)
        s, west = map(float, re.search(r"BBOX\[([-\d.]+),\s*([-\d.]+)", w).groups()); x0, y0 = g.transform(west, s); d = GRID[model]
        return {h: tuple(round((v - o) / d) for v, o in zip(g.transform(lo, la)[::-1], (y0, x0))) for h, (la, lo) in HILLS.items()}
    if model == "ncep_gfs013": la0, dy, dx = -89.912125, 2 * 89.912125 / (ny - 1), 360 / nx
    elif model == "dwd_icon": la0, dy, dx = -90.0, .125, .125          # 2879 columns, one short of a full circle
    else: la0, dy, dx = -90.0, 180 / (ny - 1), 360 / nx
    return {h: (round((la - la0) / dy), round((lo + 180) / dx) % nx) for h, (la, lo) in HILLS.items()}

def daysum(times, vals, step0):
    """Water per gauge day. A step holds the water since the step before; steps crossing midnight are split by time."""
    tot, cov = collections.Counter(), collections.Counter(); start = times[0] - step0; H = dt.timedelta(hours=8)
    for t, v in zip(times, vals):
        a, whole, start = start, (t - start).total_seconds(), t
        if v != v or whole <= 0: continue
        while a < t:
            day = (a - H).date(); e = min(t, dt.datetime(day.year, day.month, day.day, tzinfo=UTC) + dt.timedelta(1) + H)
            s = (e - a).total_seconds(); tot[day] += float(v) * s / whole; cov[day] += s; a = e
    return {d.isoformat(): round(tot[d] / 25.4, 3) for d in sorted(tot) if cov[d] >= 86400 * .95}

def runs(model):
    ks = [k for k in keys(f"data_run/{model}/") if k.endswith("/0000Z/precipitation.om")]; idx = {}
    def one(k):
        base = k.rsplit("/", 1)[0]; ts = [dt.datetime.strptime(x, "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC) for x in json.loads(get(base + "/meta.json"))["valid_times"]]
        r = rd(k); c = idx or idx.update(cells(model, *r.shape[:2])) or idx
        n = r.shape[2]; ts = ts[-n:]
        return "-".join(base.split("/")[2:5]), {h: daysum(ts, r[i:i + 1, j:j + 1, 0:n].ravel(), ts[1] - ts[0]) for h, (i, j) in c.items()}
    with cf.ThreadPoolExecutor(12) as ex: return dict(ex.map(one, ks))

def stitched(model):
    m = json.loads(get(f"data/{model}/static/meta.json")); L, dtm = m["chunk_time_length"], m["temporal_resolution_seconds"]; idx = {}
    ks = [k for k in keys(f"data/{model}/precipitation/chunk_")]
    def one(k):
        n = int(re.search(r"chunk_(\d+)", k)[1]); r = rd(k)
        if len(r.shape) == 2: (ny, nx), T = {4718592: (1536, 3072), 1038240: (721, 1440), 2882400: (1201, 2400), 4148639: (1441, 2879)}[r.shape[0]], r.shape[1]
        else: ny, nx, T = r.shape
        c = idx or idx.update(cells(model, ny, nx)) or idx; t0 = n * L * dtm; out = {}
        for h, (i, j) in c.items():
            v = r[i * nx + j:i * nx + j + 1, 0:T] if len(r.shape) == 2 else r[i:i + 1, j:j + 1, 0:T]
            out[h] = {t0 + q * dtm: float(x) for q, x in enumerate(v.ravel()) if x == x}
        return out
    A = {h: {} for h in HILLS}
    with cf.ThreadPoolExecutor(12) as ex:
        for o in ex.map(one, ks):
            for h in o: A[h].update(o[h])
    now = dt.datetime.now(UTC).timestamp(); out = {}
    for h, s in A.items():
        t = sorted(x for x in s if x < now); full = range(t[0], t[-1] + 1, dtm)
        out[h] = daysum([dt.datetime.fromtimestamp(x, UTC) for x in full], [s.get(x, float("nan")) for x in full], dt.timedelta(seconds=dtm))
    return out

if __name__ == "__main__":
    what, model = sys.argv[1:3]; o = {"runs": runs, "stitched": stitched}[what](model)
    (D / f"{what}_{model}.json").write_text(json.dumps(o)); print(what, model, len(o), {h: (len(v), min(v), max(v)) for h, v in list(o.items())[-3:]})
