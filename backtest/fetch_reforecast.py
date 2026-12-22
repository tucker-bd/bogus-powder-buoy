"""NOAA's GEFSv12 reforecasts (5 runs a day, 2000-2019) for older winters: water per 6 hours, 700 mb temperature and wind every 12 hours, out to 10 days.
python3 fetch_reforecast.py <winter start year>   every 4th midnight-UTC run, Nov 1 - Apr 12 -> data/refor_<year>.json (keeps going where it left off)
Water is on a quarter-degree grid; it is averaged over the half-degree box the page's model uses, so the two line up."""
import concurrent.futures as cf, datetime as dt, json, sys
import eccodes as ec, numpy as np
from fetch_gefs_daily import D, PTS, http
B = "https://noaa-gefs-retrospective.s3.amazonaws.com/GEFSv12/reforecast/"; MEM = ("c00", "p01", "p02", "p03", "p04"); W = np.array([1, 2, 1]) / 4
def vals(m):
    g = ec.codes_new_from_message(m); v = ec.codes_get_values(g).reshape(ec.codes_get(g, "Nj"), -1); ec.codes_release(g); q = (v.shape[0] - 1) // 360; o = []
    for la, lo in PTS.values():
        i, j = round((90 - la) * 2) * q, round((lo % 360) * 2) * q
        o.append(float(W @ v[i - 1:i + 2, j - 1:j + 2] @ W) if q == 2 else float(v[i, j]))
    return o
def fetch(a):
    day, mem, var, name = a; s = f"{day:%Y%m%d}00"; k = f"{B}{day.year}/{s}/{mem}/Days%3A1-10/{var}_{s}_{mem}.grib2"; r = http.request("GET", k + ".idx")
    if r.status != 200: return []
    L = r.data.decode().splitlines(); at = [int(x.split(":")[1]) for x in L] + [""]; o = []
    for i, x in enumerate(L):
        f = x.split(":")
        if name == "p": p = f[5].split(" ")[0].split("-"); h = int(p[1]) if int(p[1]) - int(p[0]) == 6 else 0
        else: h = int(f[5].split(" ")[0]) if f[4] == "700 mb" else 0; h = h if h % 12 == 0 else 0
        if h: m = http.request("GET", k, headers={"Range": f"bytes={at[i]}-{at[i + 1] - 1 if at[i + 1] else ''}"}); o.append((name, h, m.data)) if m.status == 206 else None
    return o
if __name__ == "__main__":
    y = int(sys.argv[1]); f = D / f"refor_{y}.json"; out = json.loads(f.read_text())["runs"] if f.exists() else {}; V = (("apcp_sfc", "p"), ("tmp_pres_abv700mb", "t"), ("ugrd_pres_abv700mb", "u"), ("vgrd_pres_abv700mb", "v"))
    with cf.ThreadPoolExecutor(20) as ex:
        for d in [dt.date(y, 11, 1) + dt.timedelta(n) for n in range(0, 163, 4)]:
            if d.isoformat() in out or d.year > 2019: continue
            A = {}
            for o in ex.map(fetch, [(d, m, *v) for m in MEM for v in V]):
                for n, h, m in o: A.setdefault((n, h), []).append(vals(m))
            if sum(len(v) == 5 for (n, _), v in A.items() if n == "p") < 40: print(y, d, "incomplete, skipped", flush=True); continue
            R = {}
            for (n, h), v in A.items(): R.setdefault(str(h), {})[n] = [round(q, 2) for q in np.mean(v, axis=0).tolist()]
            out[d.isoformat()] = R; f.write_text(json.dumps({"points": list(PTS), "runs": out}))
    print(y, len(out), "runs", flush=True)
