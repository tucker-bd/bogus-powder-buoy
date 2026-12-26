"""NOAA's GEFS ensemble average, water per 6 hours out to 16 days, from the public archive on AWS (same half-degree model the page uses).
python3 fetch_gefs.py <winter start year>   every third midnight-UTC run, Nov 1 - Apr 12 -> data/gefs_<year>.json   Needs: pip install eccodes"""
import concurrent.futures as cf, datetime as dt, json, pathlib, re, sys, threading, urllib3, os, certifi
import eccodes as ec
D = pathlib.Path(__file__).parent / "data"; B = "https://noaa-gefs-pds.s3.amazonaws.com/"
PTS = {"978": (43.764, -116.098), "370": (45.005, -116.155), "450": (43.66, -114.40), "365": (45.817, -110.897)}
ca = os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("SSL_CERT_FILE") or certifi.where(); px = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
kw = dict(maxsize=40, ca_certs=ca, timeout=30, retries=urllib3.Retry(4, backoff_factor=.3, status_forcelist=[500, 502, 503]))
http = urllib3.ProxyManager(px, **kw) if px else urllib3.PoolManager(**kw); lock = threading.Lock()
def step(a):
    day, h = a; k = f"{B}gefs.{day:%Y%m%d}/00/atmos/pgrb2ap5/geavg.t00z.pgrb2a.0p50.f{h:03d}"
    r = http.request("GET", k + ".idx")
    if r.status != 200: return day, h, None
    L = r.data.decode().splitlines(); i = next((i for i, x in enumerate(L) if ":APCP:surface:" in x), None)
    if i is None or f"{h - 6}-{h} hour acc" not in L[i]: return day, h, None
    s = int(L[i].split(":")[1]); e = str(int(L[i + 1].split(":")[1]) - 1) if i + 1 < len(L) else ""
    m = http.request("GET", k, headers={"Range": f"bytes={s}-{e}"}).data
    with lock:
        g = ec.codes_new_from_message(m); v = ec.codes_get_values(g); ec.codes_release(g)
    return day, h, [round(float(v[round((90 - la) * 2) * 720 + round((lo % 360) * 2)]), 2) for la, lo in PTS.values()]
if __name__ == "__main__":
    y = int(sys.argv[1]); days = [dt.date(y, 11, 1) + dt.timedelta(n) for n in range(0, 163, 3)]; days = [d for d in days if d <= dt.date(2026, 12, 20)]; out = {}
    with cf.ThreadPoolExecutor(36) as ex:
        for d, h, v in ex.map(step, [(d, h) for d in days for h in range(6, 385, 6)]): out.setdefault(d.isoformat(), {})[h] = v
    (D / f"gefs_{y}.json").write_text(json.dumps({"points": list(PTS), "runs": out}))
    print(y, len(out), "runs, missing steps", sum(v is None for r in out.values() for v in r.values()), "of", sum(len(r) for r in out.values()))
