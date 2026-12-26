"""Two numbers the forecast needs: inches of depth per inch of water by temperature (from the SNOTEL station,
27 winters), and how wet the models run against the gauge (last ~90 days, all Open-Meteo offers here)."""
import json, urllib.request
import pandas as pd
from backtest import D, STATION
LAT, LON, ELEV = {"978": (43.764, -116.098, 1942), "370": (45.005, -116.155, 1914), "450": (43.66, -114.40, 2557), "365": (45.817, -110.897, 2246)}[STATION]
d = json.load(open(D / f"snotel_{STATION}.json"))[0]["data"]
s = pd.DataFrame({e["stationElement"]["elementCode"]: pd.Series({v["date"]: v.get("value") for v in e["values"]}) for e in d}).astype(float)
s.index = pd.to_datetime(s.index); x = s.diff(); x["T"] = s.TOBS.rolling(2).mean()
k = x[(x.WTEQ >= .3) & (x.SNWD > 0) & x.index.month.isin([11, 12, 1, 2, 3, 4])]
g = k.groupby(pd.cut(k["T"], [-20, 15, 20, 25, 28, 31, 40]))
print(pd.DataFrame({"days": g.size(), "in depth per in water": (g.SNWD.sum() / g.WTEQ.sum()).round(1)}))
for m in ("gfs_seamless", "ecmwf_ifs025", "gem_seamless"):
    u = (f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&elevation={ELEV}&daily=precipitation_sum"
         f"&models={m}&past_days=92&forecast_days=1&timezone=America/Boise")
    r = json.load(urllib.request.urlopen(u, timeout=60))["daily"]
    f = pd.Series(r["precipitation_sum"], index=pd.to_datetime(r["time"])).astype(float) / 25.4
    o = x.PREC.reindex(f.index).where(lambda v: v >= 0); q = f.notna() & o.notna()
    mo = pd.DataFrame({"model": f[q], "gauge": o[q]}).resample("MS").sum().round(2)
    print(m, q.sum(), "days  model", f[q].sum().round(2), "gauge", o[q].sum().round(2), "gauge/model", (o[q].sum() / f[q].sum()).round(2), "r", round(f[q].corr(o[q]), 2), mo.values.tolist())
