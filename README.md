# The Bogus Buoy

A web page that gives the odds of a powder day (6 inches or more in any 24 hours) at Bogus Basin, Brundage Mountain and Sun Valley over the next 16 days, with coast buoys for the short range, a Hawaii buoy for laughs, and a scorecard that grades its own calls. Live at https://tucker-bd.github.io/bogus-powder-buoy/ (Bogus) and https://tucker-bd.github.io/bogus-powder-buoy/brundage.html (Brundage) and https://tucker-bd.github.io/bogus-powder-buoy/sunvalley.html (Sun Valley). Not run by or connected with the resorts or The Powder Buoy.

Open `index.html`, `brundage.html` or `sunvalley.html` in any browser. Each page is one self-contained file, so it can also be emailed.

## How it stays current
`.github/workflows/update.yml` runs `update.py` three times a day on GitHub. It fetches the data, rebuilds and publishes a page per hill, and adds that day's forecast to `log/<hill>-24h.json` for the scorecard. To run it by hand: `python3 update.py` (Python 3.9+, nothing to install).

## How snow is counted
`snow24.py` takes the most new snow in any 24 hours from hourly USDA station readings, credited to the day the 24 hours end. One-hour spikes and readings too fluffy to be snow (over 20 inches per inch of water) are thrown out. Depth sensors drop out most in heavy snow, so gaps up to 24 hours are bridged using USDA's checked daily depths. At Brundage, skipping them hid the snowiest days.

| | Station | Winters | Powder days a winter |
|---|---|---|---|
| Bogus Basin | 978, 6,370 ft | 27 (from 1999) | 10.7 |
| Brundage Mountain | 370 Brundage Reservoir, 6,280 ft, about 3 miles from the resort | 22 (from 2004) | 13.4 |
| Sun Valley | 537 Hyndman, 7,590 ft, about 12 miles east of Baldy | 22 (from 2004) | 6.9 |

No USDA station sits on Baldy. Hyndman was picked over Chocolate Gulch (closer, but at 6,310 ft) and Dollarhide Summit (8,390 ft, about 60% more new snow than Hyndman) because it is closest to mid-mountain height. That is a judgment call and it matters: Dollarhide gets 12.2 powder days a winter, so if Baldy's snow is more like Dollarhide's, this page's odds run low.

## Hawaii buoy, 10 to 16 days out
Share of 40 pops (buoy 51101 jumping to 15 ft) followed by 6 inches in 24 hours, against luck. 25 NOAA buoys were tested.

| | 12 to 14 days later (Powder Buoy timing) | 10 to 16 days later |
|---|---|---|
| Bogus Basin | 20% (luck 21%) | 43% (luck 37%) |
| Brundage Mountain | 43% (luck 26%, p = 0.014) | 57% (luck 46%, p = 0.09) |
| Sun Valley | 13% (luck 12%) | 33% (luck 26%, p = 0.22) |

- Bogus and Sun Valley: no better than luck.
- Brundage: promising. The published timing beat luck and nearby buoys 51001 and 51000 lean the same way, but the edge was smaller in the newer winters and 40 pops is a small sample.
- In the wide search (over 3,000 buoy, height and timing rules per hill), nothing a week or more out beat luck once the number of tries is counted.

## Oregon and Washington buoys, 1 to 3 days out
Five buoys (46005, 46002, 46089, 46050, 46029), using each day's peak waves and lowest pressure. Fit on winters through 2014-15, graded on the 11 after. Ranking score: 0.5 is a coin flip.

| | Ranking score (95% range) | Stormiest tenth of days | Quietest quarter | Normal |
|---|---|---|---|---|
| Bogus Basin | 0.64 (0.59 to 0.68) | 26% | 8% | 17% |
| Brundage Mountain | 0.64 (0.57 to 0.70) | 34% | 10% | 23% |
| Sun Valley | 0.70 (0.66 to 0.74) | 26% | 3% | 11% |

- Pressure does nearly all the work.
- It hasn't been compared with the forecast models, so it's shown beside them and not mixed in.
- It only shows from November 1 to April 12, the dates it was tested on.

Full output is in `backtest/results*.txt`; Brundage files end in `-370` and Sun Valley in `-537`.

## Known limits
- The forecast has no track record yet. The scorecard starts December 21, 2026.
- Precipitation is scaled to match the snow station over the last 90 days, a rough correction.
- Snow is the station's gain in depth, which settles, so it usually reads lower than the resort's report.
- A storm that runs past midnight can count on both days in the scorecard table. The season total counts it once.
- Open-Meteo's free service is for non-commercial use. Check its terms before this goes commercial.

## Adding another hill
1. Find the nearest SNOTEL station at a similar elevation, and check how far back its hourly depth goes.
2. Add the station number where `backtest.py`, `calibrate.py` and `nearterm.py` list 978, 370 and 537.
3. Run the tests: `cd backtest && pip install numpy pandas && export STATION=<number> && python3 fetch.py && ./get.sh`, then `normals.py`, `calibrate.py`, `backtest.py`, `nearterm.py` and `longrange.py`.
4. Add an entry to `hills.json` with that hill's own results. It builds to `<slug>.html` and joins the buttons at the top.
