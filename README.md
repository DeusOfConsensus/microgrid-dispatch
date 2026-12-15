# Microgrid dispatch and sizing (Pyomo + HiGHS)

Least-cost operation and sizing of a small site with an unreliable grid, a diesel generator,
solar PV and a battery. Both models are linear programs solved with HiGHS.

**All inputs are placeholders** (synthetic load, PV curve, outage pattern, tariff, diesel price,
equipment costs). The model structure is real; the numbers are not. Replace them with measured
data and real quotes before drawing any conclusion.

## Versions
- **v1, dispatch** (`microgrid_dispatch.py`, `run_scenarios.py`): sizes are fixed inputs; the model
  decides hourly operation. Operating cost only, so it cannot say what size to buy.
- **v2, sizing** (`microgrid_sizing.py`, `verify_sizing.py`, `run_sensitivity.py`): PV (kWp) and
  battery (kWh) are decision variables with annualised purchase costs. Still an LP, because
  capacity only multiplies fixed numbers (PV availability, C-rate, SOC fractions).

## Run
    pip install -r requirements.txt
    python microgrid_dispatch.py     # v1 baseline vs fixed PV + battery
    python run_scenarios.py          # v1 size sweep and plots
    python microgrid_sizing.py       # v2 optimal sizing
    python verify_sizing.py          # independent checks of v2
    python run_sensitivity.py        # v2 sensitivity to diesel price and capex

## v2 formulation
    minimise   operating cost of the day  +  (annualised PV and battery capex) / 365
    where annualised capex = cost x CRF(rate, life),  CRF = r(1+r)^n / ((1+r)^n - 1)

## How v2 is verified
1. With zero investment allowed, v2 reproduces v1's baseline cost exactly.
2. v1 re-evaluated at v2's optimal sizes reproduces v2's total cost.
3. v2's optimum is never worse than a brute-force grid of fixed sizes solved with v1.
4. Absurd capex -> buys nothing. Free capex -> buys up to the site limits.
5. Cheaper PV never leads to less PV.

## Reading the sensitivity plot
Optimal sizes change in **steps**, not smoothly. That is normal for an LP: the optimum sits at
a vertex of the feasible region, and as prices move it jumps to the next vertex. Under the
placeholder costs a battery only appears when diesel is dear or storage is cheap.

## Known limitations
1. **One representative day.** The same day is assumed to repeat 365 times. Seasons, rainy-season
   solar, and varying outage patterns are not captured, so battery and PV sizes are likely biased.
2. Perfect foresight of load, PV and outages. Real operation is uncertain.
3. Diesel uses a constant litres/kWh; real generators are inefficient at part load, and there
   is no generator start-up cost or minimum load (that would need binary variables: a MILP).
4. Capex is linear in size with no fixed costs, inverter replacement, O&M or battery
   degradation beyond a small wear term.
5. Synthetic data throughout.

## Next steps
1. Replace synthetic profiles with real hourly data (PVGIS for solar, a measured load).
2. Use several representative days (seasons) instead of one.
3. Add generator minimum load and start-up (MILP).
4. Add scenarios for uncertain solar and outages (stochastic programming).