"""
Microgrid site model v3: sizing over several representative days (seasons).

Differences from v2:
  * Several day types (dry, early rains, peak rains) with their own solar and weights.
  * PV and battery sizes are shared across all day types; dispatch is chosen per day type.
  * Objective is ANNUAL cost: sum(days_per_year * operating cost of that day) + annualised capex.
  * Inputs come from site_inputs.py (hostel load, seasonal solar, outage assumption).

Still a linear program. Costs are placeholders except where noted in the README.
"""
import pandas as pd
import pyomo.environ as pyo

from microgrid_dispatch import CONFIG
from microgrid_sizing import INVEST, crf
from site_inputs import HOURS, make_days

SITE_CFG = {**CONFIG,
            "grid_tariff": 36.49,       # NGN/kWh, NERC Band D non-MD (EEDC order, July 2025)
            "grid_cap_kw": 15.0,
            "diesel_price": 1400.0,     # NGN/litre: rough, see README (sources disagree)
            "diesel_l_per_kwh": 0.35,   # small generators are less efficient than big ones
            "gen_cap_kw": 5.0}
SITE_INV = {**INVEST, "pv_max_kwp": 20.0, "batt_max_kwh": 60.0}


def annual_capex_per_unit(inv):
    pv = inv["pv_cost_per_kwp"] * crf(inv["discount_rate"], inv["pv_life_years"])
    bt = inv["batt_cost_per_kwh"] * crf(inv["discount_rate"], inv["batt_life_years"])
    return pv, bt


def build_model(days, cfg=SITE_CFG, inv=SITE_INV, fixed=None):
    """fixed=(pv_kwp, batt_kwh) pins the sizes (used for baselines and cross-checks)."""
    data = {d["name"]: d for d in days}
    m = pyo.ConcreteModel()
    m.D = pyo.Set(initialize=list(data), ordered=True)
    m.T = pyo.RangeSet(0, HOURS - 1)

    m.pv_kwp = pyo.Var(domain=pyo.NonNegativeReals, bounds=(0, inv["pv_max_kwp"]))
    m.batt_kwh = pyo.Var(domain=pyo.NonNegativeReals, bounds=(0, inv["batt_max_kwh"]))
    if fixed is not None:
        m.pv_kwp.fix(fixed[0])
        m.batt_kwh.fix(fixed[1])

    NN = pyo.NonNegativeReals
    m.grid = pyo.Var(m.D, m.T, domain=NN)
    m.gen = pyo.Var(m.D, m.T, domain=NN, bounds=(0, cfg["gen_cap_kw"]))
    m.pv = pyo.Var(m.D, m.T, domain=NN)
    m.ch = pyo.Var(m.D, m.T, domain=NN)
    m.dis = pyo.Var(m.D, m.T, domain=NN)
    m.soc = pyo.Var(m.D, m.T, domain=NN)
    m.unserved = pyo.Var(m.D, m.T, domain=NN)

    m.grid_lim = pyo.Constraint(m.D, m.T, rule=lambda m, d, t: m.grid[d, t] <= cfg["grid_cap_kw"] * data[d]["up"][t])
    m.pv_lim = pyo.Constraint(m.D, m.T, rule=lambda m, d, t: m.pv[d, t] <= m.pv_kwp * data[d]["pv"][t])
    m.ch_lim = pyo.Constraint(m.D, m.T, rule=lambda m, d, t: m.ch[d, t] <= cfg["batt_c_rate"] * m.batt_kwh)
    m.dis_lim = pyo.Constraint(m.D, m.T, rule=lambda m, d, t: m.dis[d, t] <= cfg["batt_c_rate"] * m.batt_kwh)
    m.soc_lo = pyo.Constraint(m.D, m.T, rule=lambda m, d, t: m.soc[d, t] >= cfg["batt_soc_min"] * m.batt_kwh)
    m.soc_hi = pyo.Constraint(m.D, m.T, rule=lambda m, d, t: m.soc[d, t] <= cfg["batt_soc_max"] * m.batt_kwh)

    def soc_rule(m, d, t):
        prev = cfg["batt_soc_init"] * m.batt_kwh if t == 0 else m.soc[d, t - 1]
        return m.soc[d, t] == prev + cfg["batt_eta_ch"] * m.ch[d, t] - m.dis[d, t] / cfg["batt_eta_dis"]
    m.soc_dyn = pyo.Constraint(m.D, m.T, rule=soc_rule)
    m.soc_end = pyo.Constraint(m.D, rule=lambda m, d: m.soc[d, HOURS - 1] >= cfg["batt_soc_init"] * m.batt_kwh)

    m.balance = pyo.Constraint(m.D, m.T, rule=lambda m, d, t:
        m.grid[d, t] + m.gen[d, t] + m.pv[d, t] + m.dis[d, t] + m.unserved[d, t] == data[d]["load"][t] + m.ch[d, t])

    diesel_cost = cfg["diesel_price"] * cfg["diesel_l_per_kwh"]
    m.op_day = pyo.Expression(m.D, rule=lambda m, d: sum(
        cfg["grid_tariff"] * m.grid[d, t] + diesel_cost * m.gen[d, t]
        + cfg["batt_wear_cost"] * m.dis[d, t] + cfg["unserved_penalty"] * m.unserved[d, t]
        for t in m.T))
    pv_yr, bt_yr = annual_capex_per_unit(inv)
    m.annual_op = pyo.Expression(expr=sum(data[d]["weight"] * m.op_day[d] for d in m.D))
    m.annual_capex = pyo.Expression(expr=pv_yr * m.pv_kwp + bt_yr * m.batt_kwh)
    m.total = pyo.Objective(expr=m.annual_op + m.annual_capex, sense=pyo.minimize)
    return m, data


def solve_site(days, cfg=SITE_CFG, inv=SITE_INV, fixed=None):
    m, data = build_model(days, cfg, inv, fixed)
    res = pyo.SolverFactory("appsi_highs").solve(m)
    assert res.solver.termination_condition == pyo.TerminationCondition.optimal, \
        f"not optimal: {res.solver.termination_condition}"
    v = pyo.value

    dispatch, yearly = {}, dict(grid=0.0, gen=0.0, pv=0.0, unserved=0.0, load=0.0)
    for d in m.D:
        df = pd.DataFrame({
            "hour": range(HOURS), "load_kw": data[d]["load"],
            "grid_kw": [v(m.grid[d, t]) for t in m.T], "diesel_kw": [v(m.gen[d, t]) for t in m.T],
            "pv_kw": [v(m.pv[d, t]) for t in m.T], "batt_dis_kw": [v(m.dis[d, t]) for t in m.T],
            "batt_ch_kw": [v(m.ch[d, t]) for t in m.T], "soc_kwh": [v(m.soc[d, t]) for t in m.T],
            "unserved_kw": [v(m.unserved[d, t]) for t in m.T],
            "pv_available_kw": v(m.pv_kwp) * data[d]["pv"], "grid_up": data[d]["up"],
        })
        dispatch[d] = df
        w = data[d]["weight"]
        yearly["grid"] += w * df.grid_kw.sum(); yearly["gen"] += w * df.diesel_kw.sum()
        yearly["pv"] += w * df.pv_kw.sum(); yearly["unserved"] += w * df.unserved_kw.sum()
        yearly["load"] += w * df.load_kw.sum()

    return dict(
        pv_kwp=max(v(m.pv_kwp), 0.0), batt_kwh=max(v(m.batt_kwh), 0.0),
        annual_op=v(m.annual_op), annual_capex=v(m.annual_capex), annual_total=v(m.total),
        grid_kwh_yr=yearly["grid"], diesel_kwh_yr=yearly["gen"],
        diesel_litres_yr=yearly["gen"] * cfg["diesel_l_per_kwh"],
        pv_used_kwh_yr=yearly["pv"], unserved_kwh_yr=yearly["unserved"], load_kwh_yr=yearly["load"],
        dispatch=dispatch,
    )


def check_balance(result, cfg=SITE_CFG, tol=1e-6):
    import numpy as np
    for name, df in result["dispatch"].items():
        supply = df.grid_kw + df.diesel_kw + df.pv_kw + df.batt_dis_kw + df.unserved_kw
        assert np.allclose(supply, df.load_kw + df.batt_ch_kw, atol=tol), f"{name}: power balance"
        assert (df.grid_kw <= cfg["grid_cap_kw"] * df.grid_up + tol).all(), f"{name}: grid during outage"
        assert (df.pv_kw <= df.pv_available_kw + tol).all(), f"{name}: PV above availability"
        assert (df.diesel_kw <= cfg["gen_cap_kw"] + tol).all(), f"{name}: generator above rating"


if __name__ == "__main__":
    days = make_days()
    print("Solar source:", {d["name"]: d["solar_source"] for d in days})
    base = solve_site(days, fixed=(0.0, 0.0))
    best = solve_site(days)
    check_balance(base); check_balance(best)
    print(f"Load: {best['load_kwh_yr'] / 365:.1f} kWh/day, peak {max(days[0]['load']):.2f} kW")
    print(f"No investment : NGN {base['annual_total'] / 1e6:6.2f} M/yr   diesel {base['diesel_litres_yr']:,.0f} L/yr")
    print(f"Optimal       : NGN {best['annual_total'] / 1e6:6.2f} M/yr   diesel {best['diesel_litres_yr']:,.0f} L/yr")
    print(f"  PV {best['pv_kwp']:.1f} kWp, battery {best['batt_kwh']:.1f} kWh; "
          f"operating {best['annual_op'] / 1e6:.2f} M + capex {best['annual_capex'] / 1e6:.2f} M")
    print(f"  Annual benefit: NGN {(base['annual_total'] - best['annual_total']) / 1e6:.2f} M; "
          f"unserved {best['unserved_kwh_yr']:.1f} kWh")