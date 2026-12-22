# Bogus Basin powder buoy

A web page that gives the odds of a powder day (6 inches or more in 24 hours) at Bogus Basin over the next 16 days, with a Pacific buoy watch modeled on The Powder Buoy and a scorecard that grades its own calls.

Open `index.html` in any browser. Everything is inside that one file, so it can also be emailed.

## How it stays current
`.github/workflows/update.yml` runs `update.py` three times a day on GitHub. It fetches the data, rebuilds and publishes `index.html`, and adds that day's forecast to `log/bogus.json` for the scorecard. To run it by hand: `python3 update.py` (Python 3.9+, nothing to install).

## What the buoy test found
27 winters of snow at USDA station 978, against 25 NOAA buoys. Full output: `backtest/results.txt`.

| Buoy 51101 jumps to 15 ft | Followed by a 6-inch day | By luck |
|---|---|---|
| 12 to 14 days later (Powder Buoy timing) | 7 of 40 (18%) | 12% |
| 10 to 16 days later | 17 of 40 (43%) | 25% |

- The first row is too close to luck to call. The second (p = 0.007) is the strongest of 36 versions checked, so it's a lead and not proof.
- A search of 3,584 buoy, height and timing rules found none that clearly beat luck once the number of tries is counted.
- West Coast buoys do track Bogus storms, but only 0 to 3 days out.

So the buoy is shown with its real odds and doesn't change the forecast.

## Coast watch: Oregon and Washington buoys, 1 to 3 days out
Five buoys (46005, 46002, 46089, 46050, 46029), using each day's peak waves and lowest pressure. The rule was fit on winters through 2014-15 and graded on the 11 after. Full output: `backtest/results-nearterm.txt`.

- It holds up on winters it hadn't seen: a ranking score of 0.65, where 0.5 is a coin flip (95% range 0.59 to 0.69).
- A 6-inch day followed within 3 days 22% of the time on the stormiest tenth of days, 5% on the quietest quarter, 13% normally.
- Pressure does nearly all the work. Waves alone score 0.58 and add almost nothing on top of pressure.
- It hasn't been compared with the forecast models, which are probably better at this range, so it's shown beside them and not mixed in.
- It only shows from November 1 to April 12, the dates it was tested on.


## Known limits
- The forecast has no track record yet. The scorecard starts December 21, 2026.
- Precipitation is scaled to match the snow station over the last 90 days, a rough correction.
- Snow is the station's daily gain in depth, which settles, so it can read lower than the resort's report.
- Open-Meteo's free service is for non-commercial use. Check its terms before this goes commercial.

## Adding another hill
Add an entry to `hills.json` (location, elevation, SNOTEL station, buoy, snow density). It builds to `<slug>.html`. The buoy odds, snow density and normal powder-day chance must come from that hill's own test: `backtest/` is set to station 978, so change the station in `fetch.py`, `backtest.py` and `calibrate.py` first, and leave out `coast` until `nearterm.py` has been run for that hill.

Rerun the test: `cd backtest && pip install numpy pandas && python3 fetch.py && python3 backtest.py && python3 nearterm.py`
