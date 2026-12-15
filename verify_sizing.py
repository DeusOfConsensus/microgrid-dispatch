"""Independent checks of the v2 sizing model against the v1 fixed-size model."""
import numpy as np
from microgrid_dispatch import solve
from microgrid_sizing import solve_sizing, daily_capex_per_unit, INVEST

pv_day, bt_day = daily_capex_per_unit()

# 1) Brute force: v1 (fixed sizes) + capex, over a grid around the optimum.
best = solve_sizing()
brute = []
for pv in np.arange(0, 121, 10):
    for b in np.arange(0, 241, 20):
        op, _ = solve(float(pv), float(b))
        brute.append((op + pv_day * pv + bt_day * b, pv, b))
brute.sort()
print(f"LP optimum        : {best['total']:,.2f}  at PV {best['pv_kwp']:.1f}, batt {best['batt_kwh']:.1f}")
print(f"Best brute-force  : {brute[0][0]:,.2f}  at PV {brute[0][1]:.0f}, batt {brute[0][2]:.0f}")
assert best["total"] <= brute[0][0] + 1e-4, "LP is worse than a grid point: model bug"
# LP sizes are continuous, so it may beat the grid by a little; it must never lose.
# And the v1 model evaluated AT the LP's sizes must reproduce the LP's total cost:
op_at_lp, _ = solve(best["pv_kwp"], best["batt_kwh"])
recon = op_at_lp + pv_day * best["pv_kwp"] + bt_day * best["batt_kwh"]
print(f"v1 re-evaluated at LP sizes: {recon:,.2f}  (should equal LP optimum)")
assert abs(recon - best["total"]) < 1.0, "v1 and v2 disagree at the same sizes"

# 2) Limiting cases
dear = solve_sizing(inv={**INVEST, "pv_cost_per_kwp": 1e12, "batt_cost_per_kwh": 1e12})
assert dear["pv_kwp"] < 1e-6 and dear["batt_kwh"] < 1e-6, "should buy nothing when capex is absurd"
print("Absurd capex  -> buys nothing: OK")

free = solve_sizing(inv={**INVEST, "pv_cost_per_kwp": 0.0, "batt_cost_per_kwh": 0.0})
print(f"Free capex    -> PV {free['pv_kwp']:.1f} kWp, battery {free['batt_kwh']:.1f} kWh, "
      f"diesel {free['diesel_litres']:.1f} L")
assert free["total"] <= best["total"] + 1e-6, "free capacity cannot cost more"

# 3) Monotonicity: cheaper PV never leads to less PV
prev = -1.0
for mult in [2.0, 1.5, 1.0, 0.75, 0.5, 0.25]:
    r = solve_sizing(inv={**INVEST, "pv_cost_per_kwp": INVEST["pv_cost_per_kwp"] * mult})
    assert r["pv_kwp"] >= prev - 1e-6, "PV size fell as PV got cheaper"
    prev = r["pv_kwp"]
print("Cheaper PV -> never less PV: OK")
print("ALL CHECKS PASSED")