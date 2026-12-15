"""
Download real hourly solar data from PVGIS and save typical days by season.

Run this ON YOUR OWN COMPUTER (it needs internet access to the PVGIS website):
    python get_pvgis.py                       # download from the PVGIS API
    python get_pvgis.py --file pvgis.json     # or use a JSON file you downloaded by hand
It writes data/solar_typical_days.csv, which site_inputs.py then uses automatically.

Output columns: day_type, hour (local time, Nigeria = UTC+1), kw_per_kwp
PVGIS is a free service of the European Commission's Joint Research Centre.

HTTPS note: certificates are verified, always. If Python cannot find your system's root
certificates (error CERTIFICATE_VERIFY_FAILED), install `truststore` (uses the Windows/macOS
certificate store) or `certifi`:   pip install truststore certifi

NOTE: the download step was written against PVGIS's documented API but could not be run from the
environment where this file was written. The aggregation step (aggregate()) is tested separately
in verify_site.py.
"""
import argparse
import json
import os
import ssl
import urllib.parse
import urllib.request
from collections import defaultdict

from site_inputs import SITE, MONTHS, DATA_DIR

START_YEAR, END_YEAR = 2019, 2020
API_VERSIONS = ["v5_3", "v5_2"]      # try the newest first


def ssl_context():
    """A verifying SSL context, preferring the operating system's certificate store."""
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        pass
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def fetch(lat, lon):
    params = dict(lat=lat, lon=lon, startyear=START_YEAR, endyear=END_YEAR,
                  pvcalculation=1, peakpower=1, loss=14, optimalangles=1, outputformat="json")
    ctx = ssl_context()
    errors = []
    for ver in API_VERSIONS:
        url = f"https://re.jrc.ec.europa.eu/api/{ver}/seriescalc?" + urllib.parse.urlencode(params)
        try:
            with urllib.request.urlopen(url, timeout=120, context=ctx) as r:
                return json.load(r)["outputs"]["hourly"]
        except Exception as e:                       # noqa: BLE001 - collect and try next
            errors.append(f"  {ver}: {e}")
    hint = ""
    if any("CERTIFICATE_VERIFY_FAILED" in e for e in errors):
        hint = ("\nCertificate problem: run  pip install truststore certifi  and try again."
                "\nStill failing? Download the data in your browser and use:  python get_pvgis.py --file <file.json>")
    raise SystemExit("PVGIS download failed:\n" + "\n".join(errors) + hint)


def read_file(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["outputs"]["hourly"]


def aggregate(hourly):
    """hourly: list of {'time': 'YYYYMMDD:HHMM' (UTC), 'P': watts for a 1 kWp system}.
    Returns {(day_type, local_hour): mean kW per kWp}."""
    month_to_type = {m: t for t, ms in MONTHS.items() for m in ms}
    sums, counts = defaultdict(float), defaultdict(int)
    for rec in hourly:
        t = rec["time"]
        month, utc_hour = int(t[4:6]), int(t[9:11])
        local_hour = (utc_hour + 1) % 24             # Nigeria is UTC+1 all year
        key = (month_to_type[month], local_hour)
        sums[key] += float(rec["P"]) / 1000.0
        counts[key] += 1
    return {k: sums[k] / counts[k] for k in sums}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", help="PVGIS hourly JSON you downloaded manually")
    args = ap.parse_args()
    hourly = read_file(args.file) if args.file else fetch(SITE["lat"], SITE["lon"])
    agg = aggregate(hourly)
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, "solar_typical_days.csv")
    with open(path, "w") as f:
        f.write("day_type,hour,kw_per_kwp\n")
        for dt in MONTHS:
            for h in range(24):
                f.write(f"{dt},{h},{agg.get((dt, h), 0.0):.5f}\n")
    for dt in MONTHS:
        print(f"{dt:12s} daily yield: {sum(agg.get((dt, h), 0.0) for h in range(24)):.2f} kWh per kWp")
    print("saved", path)


if __name__ == "__main__":
    main()