"""Said vs happened for the page's "Can you trust the odds?" table: 6 in, 1 to 7 days ahead, winters 2020-21 to 2025-26, live limits applied.
Reads temp_rule.py's odds, each from a rule fit on the other five winters. Run temp_rule.py for each hill and its join first; writes "trust" into ../hills.json.
The input was NOAA's model alone, and the limits were set with these same winters, so the top row is a little flattering."""
import json, re, numpy as np, pandas as pd
import backtest as B
from odds import ROOT
from verify import TRUST
H = json.loads((ROOT / "hills.json").read_text())
for h in H:
    T = pd.read_csv(B.D / f"temp_{h['snotel'].split(':')[0]}.csv"); T = T[(T.k >= 1) & (T.k <= 7)]; cap = h["odds"]["temp"]["cap"]["6"]
    p = np.minimum(T.p6, T.k.map(lambda k: cap[int(k)])); b = np.digitize(p, TRUST)
    h["trust"] = [[int((b == i).sum()), round(float(p[b == i].mean()), 4), round(float(T.h6[b == i].mean()), 4)] if (b == i).any() else [0, None, None] for i in range(len(TRUST) + 1)]
    print(h["short"], h["trust"])
t = re.sub(r"\[\s+([-\d., \n]+?)\s+\]", lambda m: "[" + re.sub(r"\s+", " ", m[1]) + "]", json.dumps(H, indent=2, ensure_ascii=False)); assert json.loads(t) == H; (ROOT / "hills.json").write_text(t + "\n")
