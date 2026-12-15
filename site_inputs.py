"""
Site inputs for the hostel case study (v3).

SITE: a 12-room student hostel near AE-FUNAI, Ndufu-Alike (Ikwo), Ebonyi State.

What is real and what is not:
  * Solar    : synthetic by default (seasonal daily yields are rough assumptions). Run
               get_pvgis.py on your own computer to create data/solar_typical_days.csv; this
               module then uses real PVGIS data automatically.
  * Load     : ESTIMATED bottom-up from the appliance table below. Edit it to match the real
               building, or replace it with measurements.
  * Grid     : supply hours per day are an ASSUMPTION. Replace with your own outage log.
"""
import os
import numpy as np
import pandas as pd

HOURS = 24
DATA_DIR = "data"

SITE = dict(
    name="12-room student hostel near AE-FUNAI, Ndufu-Alike (Ikwo), Ebonyi",
    lat=6.25, lon=8.08,   # APPROXIMATE: check on a map. +-0.1 degree does not matter for solar.
)

# Representative day types. Days per year must sum to 365.
DAY_TYPES = {
    "dry":         dict(days=151, yield_kwh_per_kwp=4.3),   # Nov-Mar (harmattan haze included)
    "early_rains": dict(days=91,  yield_kwh_per_kwp=4.0),   # Apr-Jun
    "peak_rains":  dict(days=123, yield_kwh_per_kwp=3.2),   # Jul-Oct
}
MONTHS = {"dry": [11, 12, 1, 2, 3], "early_rains": [4, 5, 6], "peak_rains": [7, 8, 9, 10]}
assert sum(v["days"] for v in DAY_TYPES.values()) == 365

# (name, watts each, count, [(start_hour, end_hour_exclusive, duty_fraction), ...])
APPLIANCES = [
    ("LED room lights",          10, 24, [(18, 24, 1.0), (5, 7, 1.0)]),
    ("Phone/laptop charging",    70, 12, [(19, 24, 0.7)]),
    ("Ceiling fans",             60, 12, [(21, 24, 0.8), (0, 6, 0.8), (13, 17, 0.5)]),
    ("Mini-fridges",             90,  4, [(0, 24, 0.4)]),
    ("TV / speakers",            80,  3, [(18, 23, 0.8)]),
    ("Compound security lights", 20,  4, [(18, 24, 1.0), (0, 6, 1.0)]),
    ("Water pump",              750,  1, [(6, 7, 0.5), (17, 18, 0.5)]),
    ("Hot plates / kettles",   1000,  6, [(6, 8, 0.15), (18, 20, 0.15)]),
]


def load_by_appliance():
    """Hourly demand in kW, one column per appliance group."""
    cols = {}
    for name, watts, count, windows in APPLIANCES:
        kw = np.zeros(HOURS)
        for start, end, duty in windows:
            kw[start:end] += watts * count / 1000.0 * duty
        cols[name] = kw
    return pd.DataFrame(cols)


def load_profile():
    return load_by_appliance().sum(axis=1).values


def expected_daily_kwh():
    """Independent hand calculation of daily energy, used to check load_profile()."""
    return sum(w * c / 1000.0 * sum((e - s) * d for s, e, d in wins)
               for _, w, c, wins in APPLIANCES)


def solar_profile(day_type):
    """kW per kWp installed, by hour. Returns (profile, source_label)."""
    path = os.path.join(DATA_DIR, "solar_typical_days.csv")
    if os.path.exists(path):
        df = pd.read_csv(path)
        d = df[df.day_type == day_type].sort_values("hour")
        assert len(d) == HOURS, f"{path}: need 24 rows for day type {day_type}"
        return d.kw_per_kwp.values.astype(float), "PVGIS"
    h = np.arange(HOURS) + 0.5
    shape = np.clip(np.sin(np.pi * (h - 6.0) / 12.0), 0.0, None)
    return shape / shape.sum() * DAY_TYPES[day_type]["yield_kwh_per_kwp"], "synthetic"


def grid_availability(hours_up=10):
    """PLACEHOLDER pattern: total supply split into three windows starting 01:00, 09:00, 17:00."""
    assert 0 <= hours_up <= 24
    up = np.zeros(HOURS)
    base, extra = divmod(int(hours_up), 3)
    for i, start in enumerate([1, 9, 17]):
        for k in range(base + (1 if i < extra else 0)):
            up[(start + k) % HOURS] = 1.0
    return up


def make_days(supply_hours=10):
    load = load_profile()
    days = []
    for name, spec in DAY_TYPES.items():
        pv, src = solar_profile(name)
        days.append(dict(name=name, weight=spec["days"], load=load, pv=pv,
                         up=grid_availability(supply_hours), solar_source=src))
    return days