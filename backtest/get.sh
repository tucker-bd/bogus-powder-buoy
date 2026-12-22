#!/bin/bash
# Snow history for one station: STATION=895 ./get.sh   (buoys come from fetch.py)
python3 -c "
import fetch
u=f'https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?stationTriplets={fetch.STATION}:ID:SNTL&elements=WTEQ,SNWD,PREC,TOBS&duration=DAILY&beginDate=1999-10-01&endDate={fetch.NOW}'
(fetch.D/f'snotel_{fetch.STATION}.json').write_bytes(fetch.get(u))" && python3 fetch_hourly.py
