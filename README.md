# Microgrid dispatch v1 (Pyomo + HiGHS)

24-hour least-cost dispatch of a small site with an unreliable grid, a diesel generator,
solar PV and a battery. Linear program, solved with HiGHS.

**All inputs are placeholders** (synthetic load, PV curve, outage pattern, tariff, diesel price).
The model structure is real; the numbers are not. Replace them with measured data before
drawing any conclusion.

## Files
- `microgrid_dispatch.py`: the model (variables, constraints, objective, solve, checks)
- `run_scenarios.py`: size sweep plus plots
- `sweep_results.csv`, `dispatch_day.csv`: raw results
- `saving_heatmap.png`, `dispatch_day.png`: figures

## Run
    pip install pyomo highspy numpy pandas matplotlib
    python microgrid_dispatch.py
    python run_scenarios.py

## Model in one paragraph
For each hour: grid + diesel + PV + battery discharge + unserved = load + battery charge.
Grid is limited by outages and a connection cap, PV by availability (the rest is curtailed),
battery by power rating, state-of-charge limits and charge/discharge efficiency, and it must
end the day at least as full as it started. Objective: minimise grid cost + diesel cost +
battery wear + a large penalty on unserved energy.

## Known limitations (this is why v1 is not a design tool)
1. **Operating cost only.** PV and battery capacity are fixed inputs with no purchase cost, so
   the heatmap always says "bigger is better". It does not tell you the right size.
2. Diesel uses a constant litres/kWh. Real generators are inefficient at part load.
3. One day, perfect foresight of load, PV and outages. Real operation is uncertain.
4. No generator start-up cost or minimum load (would need binary variables, so a MILP).
5. Synthetic data throughout.

## Next steps
1. Add annualised capex and make PV and battery size decision variables (still an LP).
2. Replace the synthetic profiles with real hourly data (PVGIS for solar, a measured load).
3. Add generator minimum load and start-up (MILP).
4. Add scenarios for uncertain solar and outages (stochastic programming).