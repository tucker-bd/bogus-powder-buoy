"""NOAA's GEFS ensemble average every day of the winter: water per 6 hours out to 16 days, plus 700 mb temperature and wind and the water spread to day 10, from the public archive on AWS (same half-degree model the page uses).
python3 fetch_gefs.py <winter start year>   every midnight-UTC run, Nov 1 - Apr 12 -> data/gefsd_<year>.json (keeps going where it left off)   Needs: pip install eccodes"""
import concurrent.futures as cf, datetime as dt, json, pathlib, re, sys, threading, urllib3, os, certifi
import eccodes as ec
D = pathlib.Path(__file__).parent / "data"; B = "https://noaa-gefs-pds.s3.amazonaws.com/"
PTS = {"978": (43.764, -116.098), "370": (45.005, -116.155), "450": (43.66, -114.40), "365": (45.817, -110.897)}
ca = os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("SSL_CERT_FILE") or certifi.where(); px = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
kw = dict(maxsize=40, ca_certs=ca, timeout=30, retries=urllib3.Retry(4, backoff_factor=.3, status_forcelist=[500, 502, 503]))
http = urllib3.ProxyManager(px, **kw) if px else urllib3.PoolManager(**kw); lock = threading.Lock(); FAR = 264      # upper-air fields and spread out to day 10
def points(m):
    with lock: g = ec.codes_new_from_message(m); v = ec.codes_get_values(g); ec.codes_release(g)
    return [round(float(v[round((90 - la) * 2) * 720 + round((lo % 360) * 2)]), 2) for la, lo in PTS.values()]
def grab(k, want):
    """{name: [value at each hill]} for the fields named in want, in one request per file (they are cut from one byte range)."""
    r = http.request("GET", k + ".idx")
    if r.status != 200: return {}
    L = r.data.decode().splitlines(); at = [int(x.split(":")[1]) for x in L] + [None]; out = {}; J = {n: next((i for i, x in enumerate(L) if t in x), None) for n, t in want.items()}
    groups = {}
    for n, i in J.items():
        if i is not None: groups.setdefault(n[0] == "p", []).append((n, i))          # p... = water, kept apart from the upper-air block
    for q in groups.values():
        a, b = min(i for _, i in q), max(i for _, i in q); e = "" if at[b + 1] is None else at[b + 1] - 1
        m = http.request("GET", k, headers={"Range": f"bytes={at[a]}-{e}"}).data
        for n, i in q: out[n] = points(m[at[i] - at[a]:None if at[i + 1] is None else at[i + 1] - at[a]])
    return out
def step(a):
    day, h = a; k = f"{B}gefs.{day:%Y%m%d}/00/atmos/pgrb2ap5/%s.t00z.pgrb2a.0p50.f{h:03d}"; acc = f":APCP:surface:{h - 6}-{h} hour acc"
    try:
        o = grab(k % "geavg", {"p": acc, **({"t": ":TMP:700 mb:", "u": ":UGRD:700 mb:", "v": ":VGRD:700 mb:"} if h <= FAR else {})})
        if h <= FAR: o.update({"ps": v for v in grab(k % "gespr", {"p": acc}).values()})
        return day, h, o
    except Exception: return day, h, {}
if __name__ == "__main__":
    y = int(sys.argv[1]); days = [dt.date(y, 11, 1) + dt.timedelta(n) for n in range(163)]; f = D / f"gefsd_{y}.json"; out = json.loads(f.read_text())["runs"] if f.exists() else {}
    todo = [(d, h) for d in days for h in range(6, 385, 6) if "p" not in out.get(d.isoformat(), {}).get(str(h), {})]
    with cf.ThreadPoolExecutor(24) as ex:
        for n, (d, h, v) in enumerate(ex.map(step, todo)):
            out.setdefault(d.isoformat(), {})[str(h)] = v
            if n % 1500 == 1499: f.write_text(json.dumps({"points": list(PTS), "runs": out}))
    f.write_text(json.dumps({"points": list(PTS), "runs": out})); print(y, len(out), "runs, missing steps", sum("p" not in v for r in out.values() for v in r.values()), "of", sum(len(r) for r in out.values()), flush=True)
