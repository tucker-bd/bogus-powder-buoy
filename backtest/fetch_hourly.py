"""Hourly SNOTEL depth, water and precipitation for every winter (backtest/data, not committed)."""
import concurrent.futures as cf, json, urllib.request
from fetch import D, STATION, TRIPLET
def one(y):
    f = D / f"hourly_{y}.json" if STATION == "978" else D / f"hourly_{STATION}_{y}.json"
    if not f.exists():
        u = (f"https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?stationTriplets={TRIPLET}&elements=SNWD,WTEQ,PREC&duration=HOURLY"
             f"&beginDate={y}-10-25%2000:00&endDate={y+1}-04-20%2023:00")
        f.write_bytes(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "snow-research/0.1"}), timeout=100).read())
    d = json.loads(f.read_text())
    return y, {e["stationElement"]["elementCode"]: len(e["values"]) for e in d[0]["data"]} if d else {}
if __name__ == "__main__":
    with cf.ThreadPoolExecutor(6) as ex:
        for r in ex.map(one, range(1999, 2027)): print(*r)
