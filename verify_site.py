"""Independent checks of the v3 site model (run: python verify_site.py)."""
import numpy as np

import microgrid_dispatch as v1
from microgrid_sizing import solve_sizing, INVEST
from microgrid_site import solve_site, check_balance, SITE_CFG, SITE_INV, annual_capex_per_unit
from site_inputs import (make_days, load_profile, expected_daily_kwh, DAY_TYPES, grid_availability,
                         HOURS)
from get_pvgis import aggregate

# 1) Regression: one 365-day "season" with v2's inputs must reproduce v2 exactly.
days_v2 = [dict(name="all", weight=365, load=v1.load_profile(), pv=v1.pv_profile(),
                up=v1.grid_availability(), solar_source="v1")]
r3 = solve_site(days_v2, cfg=v1.CONFIG, inv=INVEST)
r2 = solve_sizing()
assert abs(r3["annual_total"] - 365 * r2["total"]) < 1.0, "v3 does not reproduce v2 cost"
assert abs(r3["pv_kwp"] - r2["pv_kwp"]) < 1e-3 and abs(r3["batt_kwh"] - r2["batt_kwh"]) < 1e-3
print(f"1. Regression vs v2: OK (annual {r3['annual_total']:,.0f} = 365 x {r2['total']:,.0f})")

# 2) Load builder equals an independent hand calculation of daily energy.
assert abs(load_profile().sum() - expected_daily_kwh()) < 1e-9
print(f"2. Load profile energy matches appliance table: OK ({expected_daily_kwh():.2f} kWh/day)")

# 3) Solar bookkeeping: weighted mean daily yield equals the assumptions (synthetic data only).
days = make_days()
if all(d["solar_source"] == "synthetic" for d in days):
    for d in days:
        assert abs(d["pv"].sum() - DAY_TYPES[d["name"]]["yield_kwh_per_kwp"]) < 1e-9
    print("3. Synthetic solar yields match assumptions: OK")
else:
    print("3. Real solar data in use; yields:",
          {d["name"]: round(float(d["pv"].sum()), 2) for d in days})

# 4) Brute force over fixed sizes can never beat the LP, and re-evaluating at the LP sizes agrees.
best = solve_site(days)
check_balance(best)
brute = []
for pv in np.arange(0, 7, 1.0):
    for b in np.arange(0, 17, 2.0):
        brute.append((solve_site(days, fixed=(float(pv), float(b)))["annual_total"], pv, b))
brute.sort()
print(f"4. LP {best['annual_total']:,.0f} vs best grid point {brute[0][0]:,.0f} (PV {brute[0][1]:.0f}, batt {brute[0][2]:.0f})")
assert best["annual_total"] <= brute[0][0] + 1e-3, "LP worse than a fixed-size point: bug"
recon = solve_site(days, fixed=(best["pv_kwp"], best["batt_kwh"]))["annual_total"]
assert abs(recon - best["annual_total"]) < 1.0, "fixed-size re-solve disagrees with LP"
print("   LP never loses to the grid; re-solve at LP sizes agrees: OK")

# 5) Analytic limit: grid always up -> buy nothing, pay tariff x energy.
days24 = make_days(supply_hours=24)
r24 = solve_site(days24)
expected = SITE_CFG["grid_tariff"] * load_profile().sum() * 365
assert r24["pv_kwp"] < 1e-6 and r24["batt_kwh"] < 1e-6 and r24["diesel_litres_yr"] < 1e-6
assert abs(r24["annual_total"] - expected) < 1.0, (r24["annual_total"], expected)
print(f"5. 24h grid supply -> no investment, cost = tariff x energy ({expected:,.0f}): OK")

# 6) Absurd capex -> buys nothing.
dear = solve_site(days, inv={**SITE_INV, "pv_cost_per_kwp": 1e12, "batt_cost_per_kwh": 1e12})
assert dear["pv_kwp"] < 1e-6 and dear["batt_kwh"] < 1e-6
print("6. Absurd capex -> buys nothing: OK")

# 7) PVGIS aggregation: UTC->local shift and season mapping, on fake records.
fake = [{"time": "20200115:%02d10" % h, "P": 1000.0 * h} for h in range(24)] + \
       [{"time": "20200715:0510", "P": 500.0}]
agg = aggregate(fake)
assert abs(agg[("dry", 6)] - 5.0) < 1e-9          # UTC hour 5 -> local hour 6, 5000 W -> 5.0 kW
assert abs(agg[("peak_rains", 6)] - 0.5) < 1e-9   # July maps to peak_rains
assert abs(agg[("dry", 0)] - 23.0) < 1e-9         # UTC hour 23 wraps to local hour 0
print("7. PVGIS aggregation (timezone and season mapping): OK")
print("ALL CHECKS PASSED")