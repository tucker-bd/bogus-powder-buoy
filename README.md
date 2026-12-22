# The Bogus Buoy

A web page that gives the odds of a powder day (6 inches or more in any 24 hours) at Bogus Basin over the next 16 days, with coast buoys for the short range, a Hawaii buoy for laughs, and a scorecard that grades its own calls. Live at https://tucker-bd.github.io/bogus-powder-buoy/. Not run by or connected with Bogus Basin or The Powder Buoy.

Open `index.html` in any browser. Everything is inside that one file, so it can also be emailed.

## How it stays current
`.github/workflows/update.yml` runs `update.py` three times a day on GitHub. It fetches the data, rebuilds and publishes `index.html`, and adds that day's forecast to `log/bogus-24h.json` for the scorecard. To run it by hand: `python3 update.py` (Python 3.9+, nothing to install).

## How snow is counted
`snow24.py` takes the most new snow in any 24 hours from hourly readings at USDA station 978, credited to the day the 24 hours end. One-hour spikes and readings too fluffy to be snow (over 20 inches per inch of water) are thrown out. Of 289 powder days found since 1999, 285 are backed by USDA's checked daily depths (`backtest/results-normals.txt`).

## Hawaii buoy, 10 to 16 days out
27 winters of snow against 25 NOAA buoys. Full output: `backtest/results.txt` and `results-longrange.txt`.

| Buoy 51101 jumps to 15 ft | Followed by 6 inches in 24 hours | By luck |
|---|---|---|
| 12 to 14 days later (Powder Buoy timing) | 8 of 40 (20%) | 20% |
| 10 to 16 days later | 16 of 40 (40%) | 36% |

- No better than luck. An earlier version counted midnight-to-midnight snow and showed 43% against 25% for the wider window. That edge went away with the better count.
- Of 3,584 buoy, height and timing rules, none a week or more out beat luck once the number of tries is counted.

## Oregon and Washington buoys, 1 to 3 days out
Five buoys (46005, 46002, 46089, 46050, 46029), using each day's peak waves and lowest pressure. Fit on winters through 2014-15, graded on the 11 after. Full output: `backtest/results-nearterm.txt`.

- It holds up on winters it hadn't seen: a ranking score of 0.63, where 0.5 is a coin flip (95% range 0.58 to 0.68).
- Six inches in 24 hours followed within 3 days 27% of the time on the stormiest tenth of days, 9% on the quietest quarter, 18% normally.
- Pressure does nearly all the work.
- It hasn't been compared with the forecast models, so it's shown beside them and not mixed in.
- It only shows from November 1 to April 12, the dates it was tested on.

## Known limits
- The forecast has no track record yet. The scorecard starts December 21, 2026.
- Precipitation is scaled to match the snow station over the last 90 days, a rough correction.
- Snow is the station's gain in depth, which settles, so it usually reads lower than the resort's report.
- A storm that runs past midnight can count on both days in the scorecard table. The season total counts it once.
- Open-Meteo's free service is for non-commercial use. Check its terms before this goes commercial.

## Adding another hill
Add an entry to `hills.json` (location, elevation, SNOTEL station, buoy, snow density). It builds to `<slug>.html`. The buoy odds, snow density and normal powder-day chance must come from that hill's own test: `backtest/` is set to station 978, so change the station in `fetch.py`, `backtest.py` and `calibrate.py` first, and leave out `coast` until `nearterm.py` has been run for that hill.

Rerun the test: `cd backtest && pip install numpy pandas && python3 fetch.py && python3 fetch_hourly.py && python3 normals.py && python3 backtest.py && python3 nearterm.py && python3 longrange.py`
