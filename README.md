# The Bogus Buoy

A web page that gives the odds of a powder day (6 inches or more in any 24 hours) at Bogus Basin, Brundage Mountain, Sun Valley and Bridger Bowl (Montana) over the next 16 days, with coast buoys for the short range, a Hawaii buoy for laughs, and a scorecard that grades its own calls. Live at https://tucker-bd.github.io/bogus-powder-buoy/ (Bogus) and https://tucker-bd.github.io/bogus-powder-buoy/brundage.html (Brundage) and https://tucker-bd.github.io/bogus-powder-buoy/sunvalley.html (Sun Valley) and https://tucker-bd.github.io/bogus-powder-buoy/bridger.html (Bridger Bowl). Not run by or connected with the resorts or The Powder Buoy.

Open `index.html`, `brundage.html`, `sunvalley.html` or `bridger.html` in any browser. Each page is one self-contained file, so it can also be emailed.

## How it stays current
`.github/workflows/update.yml` runs `update.py` three times a day on GitHub. It fetches the data, rebuilds and publishes a page per hill, and adds that day's forecast to `log/<hill>-24h.json` for the scorecard. To run it by hand: `python3 update.py` (Python 3.9+, nothing to install).

## How the odds are made
Five weather models (GFS, NOAA's AI model AIGEFS, ECMWF, ECMWF's AI model AIFS, GEM), each run many times. Their average water is scaled to the snow station using past winters, then a rule turns it into the chance of 3, 6 or 12 inches in 24 hours. The rule comes from NOAA's GEFS forecasts over six winters (2020-21 to 2025-26) and was graded on winters it hadn't seen (`backtest/odds.py`).

**Temperature (added December 22, 2026).** For 3 and 6 inches on days 0 to 9, and the first two summary boxes, the rule also uses the temperature near 10,000 feet (700 mb) while the snow falls (`backtest/temp_rule.py`). Four ideas were tested on every day of the six winters, with the pass mark set beforehand (`backtest/better.py`, `results-better.txt`). Extra error cut for 6 inches, days 0 to 9:

| Idea | Three hills | Bogus | Brundage | Sun Valley | Used? |
|---|---|---|---|---|---|
| Temperature | +4.2% (1.2 to 6.4) | +8.2% | +3.8% | +0.8% (within noise) | Yes |
| Wind direction aloft | +0.4% (-0.6 to 1.4) | +2.1% | -1.1% | +0.5% | No |
| Three times as many storms | 0.0% (0.0 to 0.1) | +0.1% | +0.1% | 0.0% | Not on its own |
| Agreement between runs | 0.0% (-0.2 to 0.1) | -0.1% | +0.1% | -0.1% | No |

Sun Valley's numbers are for Dollarhide Summit, which replaced Hyndman on December 22, 2026. Temperature was first chosen with Hyndman (+4.9% for the three hills) and still passes with Dollarhide.

12-inch odds and days 10 to 15 still use water alone. If the temperature feed is missing, everything falls back to water alone.

Before temperature was added, the water-only rule did this:

How much it beats "normal for winter" for 6 inches (0 = no better, 100% = perfect):

| Days ahead | Bogus | Brundage | Sun Valley |
|---|---|---|---|
| 1-3 | 26% | 31% | 44% |
| 4-6 | 12% | 21% | 25% |
| 7-9 | 7% | 6% | 13% |
| 10-12 | 2% (within noise) | 4% | 4% |
| 13-14 | none | none | none (within noise) |

- Odds for days 0 to 9 stop at what the 150 boldest test calls at that range delivered (74 to 76% through day 3, 64% days 4 to 6, 46% days 7 to 9 for 6 inches), and days 10 to 15 at 40%, from the 50 boldest. The three hills are pooled, so changing a station moves these limits for all of them. That fix was chosen after seeing the same winters, so it's cautious, not separately tested.
- The rule was built on GEFS alone. `backtest/blend.py` fed it a GFS, ECMWF and GEM blend instead, 1 to 7 days ahead since January 2024 (`results-blend.txt`). The blend tied GEFS's 31-run average (+0.4%, 95% -1.9 to +2.6) and beat GFS's single run by 7% (4.3 to 9.6). Adding AIFS made no clear difference. So blending does no harm, but a gain isn't proven. In the middle it ran a little bold (said 47%, happened 38%); GEFS alone didn't (47%, 46%). These were each model's single main run, which is noisier than the ensembles the page uses, so nothing was changed. `log/` keeps both the tested odds and the plain share of model runs so they can be compared.
- 12-inch odds rest on very few storms. Treat them as rough.
- AIFS was added because it improved the blend at every range tested out to 8 days, October 1 to December 20, 2026 (`backtest/results-models.txt`). Its own record is short: one fall, plus one full winter for scaling.
- NOAA's AI model (AIGEFS) was added December 22, 2026. The pass mark, set beforehand, was a clear gain over days 1 to 8. It cut the error in daily water by 2.8 points (95% range 0.4 to 5.0), October 2 to December 20 (`backtest/newmodels.py`, `results-newmodels.txt`). Limits: one fall, and the test used its single run (AIGFS) because the 31-run version has no archive as issued. Its scaling matches it to the other models over 89 days (`backtest/ai_scale.py`), so it is rougher than theirs.
- Germany's ICON failed the same test (+0.8 points, -1.4 to 2.5, October 2 to December 6). It helped on days 0 to 2 and not after, and it stops at 7.5 days. A short-range-only version was not tested as its own idea, so it stays out for now.
- Scaling by past winters beat the old 90-day method for GFS, ECMWF and GEM.
- NOAA's National Blend scored badly in the same check, but its archived files may not have been read correctly, so it was left out and not judged.

## Change since yesterday
Arrows compare the odds now with the first forecast saved the day before, and skip changes under 3 points. They only show when both were made the same way (same rule, station, scaling and models answering), so a change in method never looks like a change in the weather.

## Model check panel
Compares our model runs with the Weather Service (tomorrow through three days out) and HRRR (tomorrow only), and says how closely the models agree for days 4 to 10: "Little or no snow" when all are under 1 inch, "Pretty sure" when they are within 1 inch (or 40% of the highest), "Snow likely, amount unclear" when all say 1 inch or more, otherwise "Toss-up". Those cutoffs are judgment calls, not tested. These don't change the odds. Missing sources drop out of the table.

## Coast rule trial
Adding wind, pressure trend and station temperature to the Oregon/Washington rule cut its error by a further 1 to 2 points at all three hills, though at Sun Valley that is within noise (`backtest/gated.py`). Used as an on/off gate it was right slightly more often but threw away 7 to 21 real powder windows per hill, so it's a blend, shown as a trial beside the old rule. No archive of past snow levels was available, so station temperature stands in.

## Grading
`verify.py` grades the frozen forecasts in `log/` against the station and writes `log/scores.md`. Full records start December 21, 2026; earlier forecasts can't be recovered. To measure how much lower the settling station reads than the resort, add `stakes/<hill>.csv` with lines like `2026-12-26,7`.

## Can you trust the odds?
The scorecard's table and reliability chart compare what the 6-inch odds said with how often it happened, 1 to 7 days ahead (`backtest/trust.py`). Past winters are graded with a rule fit on the other five. They used NOAA's model alone, and the limits on the boldest odds came from the same winters, so the top row is a little flattering. This winter's results join automatically after 30 graded days and 5 powder days (`trust` in `verify.py`).

## Bridger Bowl (added December 25, 2026)
Uses Brackett Creek (365, Montana), 7,370 ft, about 5 miles north and close to mid-mountain. Its past season gains tracked the resort's published totals a little better than nearby Sacajawea's (0.82 against 0.77 over eight seasons). Same tests as the Idaho hills, with these differences:
- Brackett Creek has no depth readings for 2023-24, so the odds rest on five winters (2020-21 to 2022-23, 2024-25, 2025-26), not six.
- Error cut for 6 inches: 25% on days 1 to 3, 11% on days 4 to 6, 3% on days 7 to 9, nothing clear after that (`results-odds-365.txt`, before temperature). Temperature took days 0 to 9 from 13% to 17% and helped in 4 of 5 winters.
- The boldest calls past day 3 came up 14 to 23 points short, so 6-inch odds stop at 46% on days 4 to 6 and 26% after that. As with the other limits, that was decided after seeing the same winters. The Idaho hills' odds and limits didn't change.
- The models run much drier here than in Idaho (NOAA's needs multiplying by 2.49), but steadily so: 2.32 to 2.62 in every winter.
- AIGEFS is matched using the close-up GFS's own long-run factor (`ai_scale.py`), because the half-degree factor doesn't fit the close-up model at this spot.
- Older winters, 2004-05 to 2019-20 (`older.py`): a rule fit only on the recent winters beat guessing the average in all 16, with 13% less error (10 to 16), and its average odds matched (said 11%, happened 11%). Before limits, calls over 55% ran high (said 70%, happened 47%), as in Idaho. Fitting on the older winters too (+0.3%) or adding wind direction (-0.3%) made no clear difference, so neither is used.
- The Oregon and Washington buoys scored 0.57 (0.49 to 0.64; 0.5 is a coin flip), so the coast watch is left off the page.
- Hawaii pops did no better than luck: 15% against 18% (12 to 14 days), 31% against 38% (10 to 16 days), 39 pops.
- Bridger Bowl's terms of use don't allow scripts to read its site, so the page links to its snow report and nothing is collected from it.

## NOAA's long-range outlook
The box under "Days 4 to 10" shows the state's line (Idaho, or western Montana for Bridger Bowl) from the Climate Prediction Center's 6-10 and 8-14 day outlooks, and the strongest heavy-snow risk in its hazards outlook that names the Rockies, Intermountain West or Idaho, quoted as written. Both come from the Weather Service's text feed (`noaa` in `update.py`). It isn't part of the odds and hasn't been tested here. The first one each day is saved in `log/noaa-outlook.json` (Montana in `noaa-outlook-montana.json`) for grading later. Outlooks over 3 days old, or past their dates, are dropped.

## Resort snow reports
Each update reads the snow totals printed on the three Idaho resorts' public report pages (`report` in `hills.json`, `resort_parse` in `update.py`) and saves them in `log/<hill>-resort.json`. The page shows the latest one and up to a week beside the USDA station. The odds are still graded on the station, which is what they were built on. If a page changes its wording, or a number looks impossible, the page says the resort report is missing instead of guessing. Reports over a day old are dropped.

## Older winters and storm direction
`backtest/fetch_reforecast.py` pulls NOAA's older forecasts (5 runs a day) for winters 2004-05 to 2019-20, and `older.py` grades them (`results-older.txt`), 6 inches, days 0 to 8:
- Today's rule, which never saw those winters, beat guessing the average in all 16 (21% less error). Its average odds were close in the strong El Nino winters of 2009-10, 2015-16 and 2023-24. Bold calls ran high in the older winters (said 46%, happened 34%), possibly because of the fewer runs.
- Fitting on the older winters too gained 0.3%, within noise, so it wasn't adopted.
- Wind direction (southwest from northern California, west from Oregon and Washington) helped in 19 of 22 winters but by only 0.5%, and a rule using it plus all the winters wasn't clearly better than the live one (+0.4%, 95% -0.5 to +1.4). Not used.
- South wind up the Big Wood River didn't improve Sun Valley's odds, on six winters (`southwind.py`) or on 22.

## How snow is counted
`snow24.py` takes the most new snow in any 24 hours from hourly USDA station readings, credited to the day the 24 hours end. One-hour spikes and readings too fluffy to be snow (over 20 inches per inch of water) are thrown out. Depth sensors drop out most in heavy snow, so gaps up to 24 hours are bridged using USDA's checked daily depths. At Brundage, skipping them hid the snowiest days.

| | Station | Winters | Powder days a winter |
|---|---|---|---|
| Bogus Basin | 978, 6,370 ft | 27 (from 1999) | 10.7 |
| Brundage Mountain | 370 Brundage Reservoir, 6,280 ft, about 3 miles from the resort | 22 (from 2004) | 13.4 |
| Sun Valley | 450 Dollarhide Summit, 8,390 ft, about 14 miles west of Baldy | 22 (from 2004) | 12.2 |
| Bridger Bowl | 365 Brackett Creek, 7,370 ft, about 5 miles from the resort | 21 (from 2004, no 2023-24) | 10.6 |

No USDA station sits on Baldy. Dollarhide Summit replaced Hyndman (7,590 ft, 6.9 powder days a winter) on December 22, 2026, at the owner's request. The weather models are still read at Baldy, with temperature set for Dollarhide's height and water scaled to Dollarhide's gauge. Forecasts saved for Hyndman are in `log/old/` and aren't graded.

## Hawaii buoy, 10 to 16 days out
Share of 40 pops (buoy 51101 jumping to 15 ft) followed by 6 inches in 24 hours, against luck. 25 NOAA buoys were tested.

| | 12 to 14 days later (Powder Buoy timing) | 10 to 16 days later |
|---|---|---|
| Bogus Basin | 20% (luck 21%) | 43% (luck 37%) |
| Brundage Mountain | 43% (luck 26%, p = 0.014) | 57% (luck 46%, p = 0.09) |
| Sun Valley | 28% (luck 23%, p = 0.30) | 53% (luck 41%, p = 0.09) |

- Bogus and Sun Valley: no clear edge over luck.
- Brundage: promising. The published timing beat luck and nearby buoys 51001 and 51000 lean the same way, but the edge was smaller in the newer winters and 40 pops is a small sample.
- In the wide search (over 3,000 buoy, height and timing rules per hill), nothing a week or more out beat luck once the number of tries is counted.

## Oregon and Washington buoys, 1 to 3 days out
Five buoys (46005, 46002, 46089, 46050, 46029), using each day's peak waves and lowest pressure. Fit on winters through 2014-15, graded on the 11 after. Ranking score: 0.5 is a coin flip.

| | Ranking score (95% range) | Stormiest tenth of days | Quietest quarter | Normal |
|---|---|---|---|---|
| Bogus Basin | 0.64 (0.59 to 0.68) | 26% | 8% | 17% |
| Brundage Mountain | 0.64 (0.57 to 0.70) | 34% | 10% | 23% |
| Sun Valley | 0.67 (0.62 to 0.71) | 37% | 10% | 20% |

- Pressure does nearly all the work.
- It hasn't been compared with the forecast models, so it's shown beside them and not mixed in.
- It only shows from November 1 to April 12, the dates it was tested on.

Full output is in `backtest/results*.txt`; Brundage files end in `-370`, Sun Valley in `-450` and Bridger Bowl in `-365`.

## Known limits
- The live page has no track record yet. The scorecard starts December 21, 2026, and the odds changed method on December 22.
- Snow is the station's gain in depth, which settles, so it usually reads lower than the resort's report.
- A storm that runs past midnight can count on both days in the scorecard table. The season total counts it once.
- Open-Meteo's free service is for non-commercial use. Check its terms before this goes commercial.

## Adding another hill
1. Find the nearest SNOTEL station at a similar elevation, and check how far back its hourly depth goes.
2. Add the station number where `backtest.py`, `calibrate.py` and `nearterm.py` list 978, 370, 450 and 365.
3. Run the tests: `cd backtest && pip install numpy pandas && export STATION=<number> && python3 fetch.py && ./get.sh`, then `normals.py`, `calibrate.py`, `backtest.py`, `nearterm.py`, `gated.py` (after `nearterm.py`) and `longrange.py`. For the odds, add the hill's coordinates to `fetch_gefs.py`, `fetch_gefs_daily.py` and `fetch_runs.py`, refetch, then run `odds.py` and `temp_rule.py` for each station, each followed by its `join`.
4. Add an entry to `hills.json` with that hill's own results. It builds to `<slug>.html` and joins the buttons at the top.
