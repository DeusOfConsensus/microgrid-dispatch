# Project explainer: microgrid dispatch and sizing

This file explains the project twice: first in plain language for anyone, then in engineering
terms. Read Part 1 for the idea and Part 2 for the maths and the evidence. For setup and file
layout, see [README.md](README.md).

**Status:** a verified first model on an assumed case study, not a design tool. Where an input is
an estimate, this file says so.

---

## The 60-second version

A small building with unreliable grid power can get electricity from three places: the grid
(cheap, but it comes and goes), a diesel generator (always available, expensive) and, if the owner
invests, solar panels and a battery. This project builds a mathematical model that answers two
questions for an assumed 12-room student hostel near AE-FUNAI, Ndufu-Alike, Ebonyi State:

1. What should be bought, if anything (how many solar panels, how big a battery)?
2. How should everything be run hour by hour so the total yearly cost is as low as possible?

Under the assumed inputs, the answer is a **small battery (about 5 kWh) charged from the grid
whenever it is on, and no solar**. That cuts the yearly energy cost from about NGN 2.5 million to
about NGN 1.6 million. Solar loses because grid power is already cheap and the battery already
covers the outages. If the grid were more expensive, or diesel dearer, solar would start to win.
The grid tariff band is the single most important unknown.

---

# Part 1: In plain language

## The situation

The case study is an assumed typical 12-room student hostel, not a specific building. Power from
the public grid is available only some hours a day (the model assumes about 10). When it is off,
the hostel runs a diesel generator. Diesel is expensive: roughly NGN 490 for every unit of
electricity (a unit is one kilowatt-hour, kWh) against about NGN 36 per unit from the grid.

The owner could reduce the diesel bill by investing in:
- **Solar panels**, which make free electricity in the daytime.
- **A battery**, which stores electricity when it is cheap or plentiful and releases it when the
  grid is off.

Both cost money upfront. So the question is not "is solar good?" but "is it worth what it costs,
given how this building uses power?"

## What the computer does

It is given:
- how much electricity the building uses at each hour (estimated from the appliances in 12 rooms),
- how much sun there is at each hour in each season (real satellite-based data),
- when the grid is on (assumed),
- what each source costs.

It then looks for the cheapest way to run the building through a whole year, including the choice of
how much to buy. It does not try every combination one by one. The problem has a mathematical
structure (a "linear program") that lets a solver find the best answer quickly and guarantees there
is no better one under those inputs.

## What it found

The cheapest plan is to buy a **small battery** and charge it from the grid whenever the grid is
on. When the grid goes off, the battery supplies the building, and the generator runs only for the
rest. That takes diesel use from about 1,700 litres a year to about 500.

**Solar was not worth buying.** The reason is a comparison of prices:
- Electricity from solar panels works out to about NGN 145 per unit once the cost of the panels is
  spread over their life.
- Grid electricity costs about NGN 36 per unit.
- Because the battery already covers the outages, the only thing solar would replace is
  cheap grid power. That is a losing trade.

If the building paid a higher tariff, or diesel cost more, the comparison changes and solar enters
the plan. The model shows exactly where that switch happens.

## How much should you trust it?

The mathematics has been checked carefully (see Part 2). The inputs are a different matter:

| Input | Status |
|---|---|
| Grid price | Real, from a regulator's published order. Which price band the hostel pays is unknown. |
| Sunshine | Real, from the European Commission's PVGIS service for the Ndufu-Alike area. |
| How much power the building uses | An estimate built from a list of appliances. |
| How many hours the grid is on | An assumption. |
| Diesel price | Rough. Published figures disagree. |
| Solar and battery prices | Placeholders. |

So the honest reading is: *the model works, and it shows how the answer depends on the inputs. It
does not prove what this particular hostel should buy.* To get there you would replace the
estimates with measurements.

## Why it is still useful

Models like this are how energy engineers decide what to build before spending money. Even with
estimated inputs, this one shows which questions matter most: here, the tariff band and the price of
diesel matter more than anything about solar panels. That tells you what to go and measure first.

---

# Part 2: In engineering terms

## 2.1 Problem statement

Choose the installed PV capacity and battery energy capacity, and the hourly dispatch of grid,
diesel generator, PV and battery over representative days, to minimise **annual total cost**
(operating cost plus annualised capital cost) subject to meeting the load.

## 2.2 System model

Sources: grid (availability-limited), diesel generator (rating-limited), PV (irradiance-limited,
curtailment allowed), battery (power-, energy- and efficiency-limited). One bus; no network
constraints. Time step 1 hour. Three representative day types:

| Day type | Months | Days/year | PV yield (PVGIS) |
|---|---|---|---|
| dry | Nov to Mar | 151 | 4.52 kWh/kWp/day |
| early rains | Apr to Jun | 91 | 3.81 |
| peak rains | Jul to Oct | 123 | 3.55 |

## 2.3 Formulation

Indices: `d` day type, `t` hour 0..23. Sizing variables: `Ppv` (kWp), `Ebat` (kWh).
Operating variables per `(d,t)`, all >= 0: `g` grid, `x` diesel, `p` PV used, `c` charge,
`r` discharge, `s` state of charge (end of hour), `u` unserved energy.

```
Power balance        g + x + p + r + u  =  L[d,t] + c
Grid                 g <= Gmax * a[d,t]               a = 1 when the grid is up, else 0
Generator            x <= Xmax
PV                   p <= Ppv * pi[d,t]               pi = kW per kWp from PVGIS
Battery power        c <= C*Ebat,  r <= C*Ebat        C = 0.5 (C-rate)
SOC window           0.2*Ebat <= s <= Ebat
SOC dynamics         s[t] = s[t-1] + eta_c*c[t] - r[t]/eta_d      eta_c = eta_d = 0.95
Boundary conditions  s[-1] = 0.5*Ebat,   s[23] >= 0.5*Ebat        (cyclic day)
```

Objective:

```
min   sum_d w_d * sum_t ( tau*g + k_d*x + k_w*r + k_u*u )  +  A_pv*Ppv + A_bat*Ebat
```

with `w_d` days per year, `tau = 36.49` NGN/kWh, `k_d = 1400 * 0.35 = 490` NGN/kWh of diesel
(price per litre times litres per kWh), `k_w = 20` NGN/kWh battery wear proxy, and `k_u = 2000`
NGN/kWh as a very high penalty on unserved load so that demand is always met when physically
possible.

**Annualised capital cost.** `A = price * CRF`, with the capital recovery factor
`CRF = i(1+i)^n / ((1+i)^n - 1)`. With `i = 20%`, PV (25 years) gives `CRF = 0.202` and battery
(10 years) gives `CRF = 0.239`. At placeholder prices of NGN 1.05 M/kWp and NGN 450 k/kWh this is
about NGN 212 k per kWp-year and NGN 107 k per kWh-year.

## 2.4 Why this is a linear program

The sizes `Ppv` and `Ebat` only ever multiply known constants (`pi`, `C`, SOC fractions), never
another decision variable. Every constraint and the objective are therefore linear. Consequences:
- The feasible set is a convex polyhedron, so any optimum found is the **global** optimum.
- Solved in milliseconds with HiGHS (via Pyomo's `appsi_highs` interface).
- The optimum lies at a vertex, so as a parameter such as diesel price changes smoothly, the
  optimal sizes change in **steps** (visible in the sensitivity plots).

**A subtle point:** an LP does not forbid charging and discharging in the same hour. Round-trip
losses and the wear cost make that never worthwhile, so it does not occur in the results, but it is
a relaxation. Enforcing it exactly would need binary variables (a MILP).

## 2.5 Inputs and their provenance

| Input | Value | Status |
|---|---|---|
| Grid tariff | 36.49 NGN/kWh | Real: NERC Band D, non-MD, EEDC order effective 1 July 2025. Hostel's band unknown. |
| PV profile | hourly typical day per season | Real: PVGIS, local time UTC+1. |
| Load | 21.2 kWh/day, peak 2.1 kW | Estimate: bottom-up from appliance table (`site_inputs.py`). |
| Grid availability | 10 h/day: 01:00-05:00, 09:00-12:00, 17:00-20:00 | Assumption. |
| Diesel | 1,400 NGN/L at 0.35 L/kWh | Rough (reported prices ranged about 900 to 1,900 NGN/L). |
| Generator / grid limits | 5 kW / 15 kW | Assumption. |
| PV, battery price | 1.05 M NGN/kWp, 450 k NGN/kWh | Placeholders. |
| Discount rate, lives | 20%, 25 y PV, 10 y battery | Assumptions. |

The appliance-based load is built from lights, phone/laptop charging, ceiling fans, mini-fridges,
TV, compound lights, a water pump and hot plates, each with a wattage, a count, and active hours
with a duty factor.

## 2.6 Results (base case)

Figures are rounded; exact values are printed by `run_site.py` and saved in
`outputs/site_sensitivity.csv`.

| | No investment | Optimal |
|---|---|---|
| PV | 0 | 0 kWp |
| Battery | 0 | about 5 kWh |
| Annual cost | about NGN 2.5 M | about NGN 1.6 M |
| Diesel | about 1,700 L/yr | about 520 L/yr |

**Why no PV, in numbers.** Annual yield is about 1,470 kWh per kWp, so PV energy costs about
`212,000 / 1,470 = NGN 145/kWh` even if every kilowatt-hour is used. The grid costs NGN 36/kWh. With
the battery covering outages from grid-charged energy, extra PV displaces only grid energy, which is
cheaper than PV. A direct test at half the capital cost confirmed this: adding PV to the cheapest
design raised total cost.

**Why the battery is small and sensitive.** A battery cycled daily at 80% depth delivers about 290
kWh per kWh of capacity per year, so storage alone costs about `107,000 / 290 = NGN 370` per kWh
delivered, against diesel at NGN 490. The margin is thin, so the optimal size reacts strongly to
battery price and diesel price (back-of-envelope reasoning, consistent with the sweeps).

## 2.7 Sensitivity (approximate; see the CSV)

- **Tariff band.** At Band A (about NGN 210/kWh), the optimum includes roughly 1.5 kWp of PV.
- **Diesel price.** At NGN 2,000/L the battery grows to about 14 kWh and diesel use falls to zero.
- **Grid hours.** Fewer hours of supply give a larger battery (about 9 kWh at 4 h/day, about 1 kWh
  at 22 h/day).
- **Capital cost.** Halving it enlarges the battery to about 14 kWh, but PV still stays at zero.

## 2.8 Verification

All checks run with `python verify_site.py`:

1. One-season input reproduces the v2 model's cost and sizes exactly (regression).
2. Load profile energy equals an independent hand calculation from the appliance table.
3. With synthetic solar: yields equal the stated assumptions (skipped, with real yields printed,
   when PVGIS data is in use).
4. Brute force over fixed sizes never beats the LP, and a fixed-size re-solve at the LP's sizes
   reproduces its cost.
5. With 24 h of grid supply the optimum buys nothing and costs exactly `tariff x energy`.
6. Absurdly high capital cost leads to buying nothing.
7. PVGIS aggregation (UTC to local time, month to season mapping) is unit-tested on synthetic
   records.

Each solve also asserts the power balance, grid availability, PV availability and generator limits.

**What this does and does not establish.** It verifies that the model is implemented correctly and
behaves consistently. It does not validate the model against the real world: no measured load,
outage or price data has been compared against it.

## 2.9 Limitations

1. Three representative days per year; no weekday, term or holiday variation.
2. Perfect foresight of load, solar and outages (no uncertainty).
3. Constant diesel consumption per kWh; no generator minimum load or start-up cost (would need a
   MILP).
4. Capital cost is linear in size. Real systems have fixed costs (inverter, controller, installation)
   that matter a lot at this scale and would raise the cost of every investment option.
5. Flat tariff; no demand charges; battery degradation only through a small wear term.
6. Load, outages and prices are estimates (see 2.5).

## 2.10 Where it can go next

- Replace estimates with measurements (tariff band, outage log, metered load).
- Add fixed system costs, then generator minimum load and start-up (MILP).
- Add uncertainty: scenarios for solar, outages and load (stochastic programming).
- Study the **dual variables** of the power-balance constraint, which give the marginal cost of
  electricity in each hour.

---

## Glossary

- **kWh (kilowatt-hour):** the unit of electrical energy; what electricity is sold and bought in.
- **kWp:** the rated peak output of a solar array under standard test conditions.
- **Tariff band (A to E):** Nigeria's classification of what a customer pays per kWh, tied to the hours
  of supply the feeder receives.
- **Dispatch:** deciding which source supplies the load at each moment.
- **State of charge (SOC):** how full the battery is.
- **C-rate:** the battery's maximum charge or discharge power relative to its capacity.
- **Curtailment:** solar output that is available but not used.
- **LP / MILP:** linear program / mixed-integer linear program (some variables restricted to whole
  numbers, such as on/off).
- **CRF (capital recovery factor):** converts an upfront cost into an equal yearly amount over an
  asset's life, at a given discount rate.
- **Representative day:** one typical day standing in for a group of similar days in the year.

## How to reproduce

```
pip install -r requirements.txt
python get_pvgis.py        # real solar data (or use the committed data/solar_typical_days.csv)
python verify_site.py      # independent checks
python run_site.py         # figures and sensitivity into outputs/
```

Figures: `outputs/site_load.png` (estimated load by appliance), `outputs/site_dispatch.png`
(optimal hourly dispatch, dry and peak-rains day) and `outputs/site_sensitivity.png` (how the optimum
shifts with grid hours, tariff and diesel price).

## Sources

- NERC, Enugu Electricity Distribution Plc supplementary order, July 2025 (tariffs by band):
  https://nerc.gov.ng/wp-content/uploads/2025/08/EEDC_July_2025_062.pdf
- NBS average diesel price, reported by Nairametrics (November 2025, about NGN 1,410/L):
  https://nairametrics.com/2025/12/23/diesel-price-drops-2-57-to-n1409-61-in-november-nbs/
- PVGIS, European Commission Joint Research Centre: https://re.jrc.ec.europa.eu/pvg_tools/en/