"""
Microgrid sizing v2: choose PV (kWp) and battery (kWh) sizes AND the hourly dispatch together.

Change from v1: PV and battery capacity are now decision variables, and each kW/kWh you
buy has an annualised cost. The objective becomes

    total cost per day = operating cost of the day + annualised capex / 365

Still a linear program: capacity only ever multiplies a fixed number (PV availability,
C-rate, SOC fractions), never another variable.

IMPORTANT: all costs below are PLACEHOLDERS. Replace with real quotes before concluding anything.
Reuses profiles and operating parameters from microgrid_dispatch.py.
"""
import pyomo.environ as pyo
import pandas as pd
from microgrid_dispatch import (
    CONFIG, HOURS, load_profile, pv_profile, grid_availability,
)

# ----------------------------------------------------------------------------
# Placeholder investment inputs
# ----------------------------------------------------------------------------
INVEST = dict(
    pv_cost_per_kwp=1_050_000.0,    # NGN per kWp installed (placeholder)
    batt_cost_per_kwh=450_000.0,    # NGN per kWh installed (placeholder)
    pv_life_years=25,
    batt_life_years=10,
    discount_rate=0.20,             # high on purpose: cost of capital in Nigeria is high
    pv_max_kwp=300.0,               # site/roof limit
    batt_max_kwh=600.0,
)


def crf(rate, years):
    """Capital recovery factor: converts an upfront cost into an equal yearly payment."""
    return rate * (1 + rate) ** years / ((1 + rate) ** years - 1)


def daily_capex_per_unit(inv=INVEST):
    pv = inv["pv_cost_per_kwp"] * crf(inv["discount_rate"], inv["pv_life_years"]) / 365.0
    bt = inv["batt_cost_per_kwh"] * crf(inv["discount_rate"], inv["batt_life_years"]) / 365.0
    return pv, bt   # NGN per day per kWp, NGN per day per kWh


def build_sizing_model(cfg=CONFIG, inv=INVEST, load=None, pv1=None, up=None):
    load = load_profile() if load is None else load
    pv1 = pv_profile() if pv1 is None else pv1
    up = grid_availability() if up is None else up

    m = pyo.ConcreteModel()
    m.T = pyo.RangeSet(0, HOURS - 1)

    # Sizing decisions
    m.pv_kwp = pyo.Var(domain=pyo.NonNegativeReals, bounds=(0, inv["pv_max_kwp"]))
    m.batt_kwh = pyo.Var(domain=pyo.NonNegativeReals, bounds=(0, inv["batt_max_kwh"]))

    # Operating decisions
    m.grid = pyo.Var(m.T, domain=pyo.NonNegativeReals)
    m.gen = pyo.Var(m.T, domain=pyo.NonNegativeReals, bounds=(0, cfg["gen_cap_kw"]))
    m.pv = pyo.Var(m.T, domain=pyo.NonNegativeReals)
    m.ch = pyo.Var(m.T, domain=pyo.NonNegativeReals)
    m.dis = pyo.Var(m.T, domain=pyo.NonNegativeReals)
    m.soc = pyo.Var(m.T, domain=pyo.NonNegativeReals)
    m.unserved = pyo.Var(m.T, domain=pyo.NonNegativeReals)

    m.grid_lim = pyo.Constraint(m.T, rule=lambda m, t: m.grid[t] <= cfg["grid_cap_kw"] * up[t])
    m.pv_lim = pyo.Constraint(m.T, rule=lambda m, t: m.pv[t] <= m.pv_kwp * pv1[t])
    m.ch_lim = pyo.Constraint(m.T, rule=lambda m, t: m.ch[t] <= cfg["batt_c_rate"] * m.batt_kwh)
    m.dis_lim = pyo.Constraint(m.T, rule=lambda m, t: m.dis[t] <= cfg["batt_c_rate"] * m.batt_kwh)
    m.soc_lo = pyo.Constraint(m.T, rule=lambda m, t: m.soc[t] >= cfg["batt_soc_min"] * m.batt_kwh)
    m.soc_hi = pyo.Constraint(m.T, rule=lambda m, t: m.soc[t] <= cfg["batt_soc_max"] * m.batt_kwh)

    def soc_rule(m, t):
        prev = cfg["batt_soc_init"] * m.batt_kwh if t == 0 else m.soc[t - 1]
        return m.soc[t] == prev + cfg["batt_eta_ch"] * m.ch[t] - m.dis[t] / cfg["batt_eta_dis"]
    m.soc_dyn = pyo.Constraint(m.T, rule=soc_rule)
    m.soc_end = pyo.Constraint(expr=m.soc[HOURS - 1] >= cfg["batt_soc_init"] * m.batt_kwh)

    m.balance = pyo.Constraint(
        m.T,
        rule=lambda m, t: m.grid[t] + m.gen[t] + m.pv[t] + m.dis[t] + m.unserved[t] == load[t] + m.ch[t],
    )

    diesel_cost = cfg["diesel_price"] * cfg["diesel_l_per_kwh"]
    pv_day, bt_day = daily_capex_per_unit(inv)
    m.op_cost = pyo.Expression(expr=sum(
        cfg["grid_tariff"] * m.grid[t] + diesel_cost * m.gen[t]
        + cfg["batt_wear_cost"] * m.dis[t] + cfg["unserved_penalty"] * m.unserved[t]
        for t in m.T))
    m.capex_cost = pyo.Expression(expr=pv_day * m.pv_kwp + bt_day * m.batt_kwh)
    m.total = pyo.Objective(expr=m.op_cost + m.capex_cost, sense=pyo.minimize)
    return m


def solve_sizing(cfg=CONFIG, inv=INVEST):
    m = build_sizing_model(cfg, inv)
    res = pyo.SolverFactory("appsi_highs").solve(m)
    assert res.solver.termination_condition == pyo.TerminationCondition.optimal, \
        f"not optimal: {res.solver.termination_condition}"
    return dict(
        pv_kwp=max(pyo.value(m.pv_kwp), 0.0),      # clip solver noise like -1e-12
        batt_kwh=max(pyo.value(m.batt_kwh), 0.0),
        op_cost=pyo.value(m.op_cost),
        capex_cost=pyo.value(m.capex_cost),
        total=pyo.value(m.total),
        diesel_litres=sum(pyo.value(m.gen[t]) for t in m.T) * cfg["diesel_l_per_kwh"],
        pv_used_kwh=sum(pyo.value(m.pv[t]) for t in m.T),
        unserved_kwh=sum(pyo.value(m.unserved[t]) for t in m.T),
    )


if __name__ == "__main__":
    pv_day, bt_day = daily_capex_per_unit()
    print(f"Annualised capex: PV {pv_day:,.0f} NGN/day per kWp, battery {bt_day:,.0f} NGN/day per kWh")

    base = solve_sizing(inv={**INVEST, "pv_max_kwp": 0.0, "batt_max_kwh": 0.0})
    best = solve_sizing()
    print(f"\nNo investment : total {base['total']:>10,.0f} NGN/day  (diesel {base['diesel_litres']:.0f} L)")
    print(f"Optimal sizing: total {best['total']:>10,.0f} NGN/day  "
          f"PV {best['pv_kwp']:.1f} kWp, battery {best['batt_kwh']:.1f} kWh")
    print(f"  operating {best['op_cost']:,.0f} + capex {best['capex_cost']:,.0f}; "
          f"diesel {best['diesel_litres']:.0f} L; unserved {best['unserved_kwh']:.2f} kWh")
    print(f"Net daily benefit of investing: NGN {base['total'] - best['total']:,.0f}")