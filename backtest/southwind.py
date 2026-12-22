"""One tip, one test: a local snow expert says Sun Valley's storms come up the Big Wood River, so from the south. Does south wind at 700 mb add anything to today's rule (water + temperature)?
STATION=450 python3 southwind.py. Set beforehand: 6 in, days 0-9, clear gain (95% range above zero) and better in at least 5 of 6 winters. The other hills run for comparison only."""
import numpy as np, pandas as pd
import backtest as B
from better import feats, table
from odds import HILL, boot, cv
T = table(); T = T[(T.k <= 9) & T.t.notna() & T.v.notna()].reset_index(drop=True)
y = (T.m >= 6).astype(float).values; q = np.sqrt(T.x.values); X = feats(T, "temperature"); g = T.y.values
p, c = cv(X, y, g); n, _ = cv(np.column_stack([X, q * T.v / 10]), y, g)
print(f"== {HILL[B.STATION]}: south wind added to water + temperature, 6 in"); print("  days 0-9 (the test):", boot((p - y) ** 2 - (n - y) ** 2, (c - y) ** 2, T.y))
for a, b in ((0, 0), (1, 3), (4, 6), (7, 9)):
    i = ((T.k >= a) & (T.k <= b)).values; print(f"  days {a}-{b}:", boot(((p - y) ** 2 - (n - y) ** 2)[i], ((c - y) ** 2)[i], T.y[i]))
d = np.degrees(np.arctan2(-T.u, -T.v)) % 360; S = T.assign(said=p, happened=y, way=pd.cut((d + 22.5) % 360, range(0, 361, 45), labels=["N", "NE", "E", "SE", "S", "SW", "W", "NW"], right=False))
S = S[(S.k <= 3) & (S.x >= .25)]; print("  days 0-3 with a storm forecast (0.25 in of water or more), by where the wind comes from:")
print("    " + S.groupby("way", observed=True).agg(forecasts=("said", "size"), rule_said=("said", "mean"), happened=("happened", "mean"), water=("x", "mean")).round(2).to_string().replace("\n", "\n    "))
