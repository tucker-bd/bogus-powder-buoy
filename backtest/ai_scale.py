"""Water factor for NOAA's AI ensemble (AIGEFS). It has only 89 cold-season days on file and those days ran unlike a usual winter for every model, so instead of
gauge/model on those days it is matched to the other models' water, already scaled by their own past winters, over the same days."""
import json, pandas as pd
from backtest import D
H = json.loads((D.parent.parent / "hills.json").read_text()); L = lambda f: json.loads((D / f"stitched_{f}.json").read_text())
A = L("ncep_aigefs025_ensemble_mean"); O = {"gfs05": L("ncep_gfs013"), "ecmwf_ifs025": L("ecmwf_ifs025"), "ecmwf_aifs025": L("ecmwf_aifs025_single"), "gem_global": L("cmc_gem_gdps")}
GFS13 = {"365": 1.54}      # the stitched GFS is the close-up version. In Idaho the page's half-degree factor is near enough; at Bridger Bowl it isn't (2.49), so the close-up one's own gauge/model is used
for h in H:
    s = h["snotel"].split(":")[0]; w = {**h["wet"], **({"gfs05": GFS13[s]} if s in GFS13 else {})}; z = pd.DataFrame({"a": pd.Series(A[s]), **{m: pd.Series(v[s]) * w[m] for m, v in O.items()}}); z.index = pd.to_datetime(z.index)
    z = z[z.index.month.isin([11, 12, 1, 2, 3, 4])]; r = {m: round(z.loc[z[[m, "a"]].notna().all(axis=1), m].sum() / z.loc[z[[m, "a"]].notna().all(axis=1), "a"].sum(), 2) for m in O if z[[m, "a"]].notna().all(axis=1).sum() > 60}
    print(h["short"], "days", int(z.a.notna().sum()), "to match each:", r, "-> use", round(sum(r.values()) / len(r), 2))
