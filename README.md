# Microgrid dispatch and sizing (Pyomo + HiGHS)

Least-cost operation and sizing of a small site with an unreliable grid, a diesel generator,
solar PV and a battery. All models are linear programs solved with HiGHS.

**Read this first: most inputs are estimates or placeholders.** The model structure is verified;
the numbers describe an assumed site, not a measured one. See "What is real and what is not".

## Versions
- **v1, dispatch** (`microgrid_dispatch.py`, `run_scenarios.py`): sizes fixed; hourly operation only.
- **v2, sizing** (`microgrid_sizing.py`, `verify_sizing.py`, `run_sensitivity.py`): PV and battery
  sizes become decision variables with annualised purchase costs.
- **v3, hostel case study** (`site_inputs.py`, `microgrid_site.py`, `verify_site.py`, `run_site.py`,
  `get_pvgis.py`): a 12-room student hostel near AE-FUNAI, Ndufu-Alike (Ikwo), Ebonyi. Adds three
  seasonal day types, a bottom-up appliance load, and annual cost as the objective.

## Run
    pip install -r requirements.txt
    python get_pvgis.py        # optional: real solar data (needs internet); writes data/solar_typical_days.csv
    python microgrid_site.py   # v3 base case
    python verify_site.py      # independent checks
    python run_site.py         # figures and sensitivity (outputs/)

## What is real and what is not (v3)
| Input | Status |
|---|---|
| Grid tariff, 36.49 NGN/kWh | Real: NERC Band D non-MD rate in the EEDC supplementary order effective 1 July 2025. **Which band the hostel is actually on is unknown**; check a prepaid token receipt. |
| Diesel price, 1,400 NGN/L | Rough. Published figures disagree (roughly 900 to 1,900 NGN/L across 2025-26). Varied in the sensitivity runs. |
| Solar | **Synthetic** (assumed seasonal yields) until `get_pvgis.py` is run; then real PVGIS data is used automatically. |
| Load, 21 kWh/day | **Estimated** bottom-up from the appliance table in `site_inputs.py`. Replace with measurements. |
| Grid supply, 10 h/day | **Assumed** (three windows). Replace with a logged outage record. |
| PV and battery prices | **Placeholders** (1.05 M NGN/kWp, 450 k NGN/kWh, 20% discount rate). Replace with quotes. |
| Coordinates (6.25 N, 8.08 E) | Approximate. |

## Main finding under these inputs, and why it is fragile
With the Band D tariff, the cheapest design is a **small battery charged from the grid and no solar**
(about 5 kWh, saving roughly a third of annual energy cost). Because the grid-charged
battery already covers every outage, solar would only displace grid energy at about 36 NGN/kWh,
which it cannot do profitably at the placeholder prices. Solar enters the optimum when the grid is expensive (Band A) or diesel is
dear. **The grid band is the most decision-relevant unknown.** This is a statement about the
assumed inputs, not about every hostel.

## How the models are verified
v3: (1) one-season input reproduces v2 exactly, (2) load profile energy equals a hand calculation,
(3) solar yields match assumptions, (4) brute force over fixed sizes never beats the LP and a
fixed-size re-solve agrees, (5) with 24 h grid supply the answer equals tariff x energy, (6) absurd
capex buys nothing, (7) PVGIS aggregation (UTC to local time, season mapping) is unit-tested.
Note: `get_pvgis.py`'s download step could not be run in the environment where it was written.

## Known limitations
1. Three representative days per year; no weekday/weekend or term/holiday differences.
2. Perfect foresight of load, solar and outages.
3. Diesel at constant litres/kWh; no generator minimum load or start-up cost (would need a MILP).
4. Capex is linear in size. Real systems have fixed costs (inverter, charge controller, installation),
   which matter a lot for a system this small and would raise the cost of any investment.
5. No tariff structure beyond a flat rate; no battery degradation beyond a small wear term.

## Next steps
1. Run `get_pvgis.py` and replace the synthetic solar.
2. Log real outages for two weeks and replace the supply assumption.
3. Find out the real tariff band and replace the appliance table with measurements.
4. Add fixed system costs, then generator minimum load and start-up (MILP).
5. Add uncertainty scenarios (stochastic programming).

## Sources
- NERC, Enugu Electricity Distribution Plc supplementary order, July 2025 (tariffs by band):
  https://nerc.gov.ng/wp-content/uploads/2025/08/EEDC_July_2025_062.pdf
- NBS average diesel price, reported by Nairametrics (November 2025, about 1,410 NGN/L):
  https://nairametrics.com/2025/12/23/diesel-price-drops-2-57-to-n1409-61-in-november-nbs/
- PVGIS (European Commission JRC): https://re.jrc.ec.europa.eu/pvg_tools/en/