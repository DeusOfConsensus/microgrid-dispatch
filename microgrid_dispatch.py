"""
Microgrid dispatch v1: 24-hour least-cost operation of a small Nigerian site.

Sources : unreliable grid, diesel generator, solar PV, battery storage.
Decision: hourly output of every source and the battery charge/discharge, so that
          demand is met at the lowest operating cost.
Type    : Linear program (LP), solved with HiGHS through Pyomo.

IMPORTANT: every number in CONFIG and in the profile functions is a PLACEHOLDER
(synthetic data). Replace them with measured load, real tariffs and real fuel
prices before drawing any conclusion. The structure of the model is the point of v1.
"""
import numpy as np
import pandas as pd
import pyomo.environ as pyo

HOURS = 24

# ----------------------------------------------------------------------------
# Placeholder inputs (replace with real data)
# ----------------------------------------------------------------------------
CONFIG = dict(
    grid_tariff=200.0,       # NGN per kWh, placeholder
    grid_cap_kw=80.0,        # connection limit, kW
    diesel_price=1300.0,     # NGN per litre, placeholder
    diesel_l_per_kwh=0.30,   # litres per kWh, constant (simplification)
    gen_cap_kw=60.0,         # generator rating, kW
    batt_eta_ch=0.95,        # charging efficiency
    batt_eta_dis=0.95,       # discharging efficiency
    batt_c_rate=0.5,         # max power as a fraction of capacity per hour (C/2)
    batt_soc_min=0.20,       # fraction of capacity kept in reserve
    batt_soc_max=1.00,
    batt_soc_init=0.50,      # start-of-day state of charge; end of day must match
    batt_wear_cost=20.0,     # NGN per kWh discharged (degradation proxy)
    unserved_penalty=2000.0, # NGN per kWh of unmet demand (very high on purpose)
)


def load_profile():
    """Synthetic daily load (kW): small campus or commercial site with an evening peak."""
    h = np.arange(HOURS)
    base = 18.0
    morning = 14.0 * np.exp(-0.5 * ((h - 10) / 3.0) ** 2)
    evening = 26.0 * np.exp(-0.5 * ((h - 19) / 2.5) ** 2)
    return base + morning + evening


def pv_profile():
    """Synthetic PV output per kWp installed (kW/kWp): clear-sky bell, derated."""
    h = np.arange(HOURS) + 0.5
    return np.clip(np.sin(np.pi * (h - 6.0) / 12.0), 0.0, None) * 0.80


def grid_availability():
    """1 = grid is up in that hour. Placeholder outage pattern (about 10 h/day of supply)."""
    up = np.zeros(HOURS)
    up[[0, 1, 2, 3, 13, 14, 15, 16, 17, 22]] = 1.0
    return up


# ----------------------------------------------------------------------------
# Model
# ----------------------------------------------------------------------------
def build_model(pv_kwp, batt_kwh, load, pv_per_kwp, grid_up, cfg=CONFIG):
    m = pyo.ConcreteModel()
    m.T = pyo.RangeSet(0, HOURS - 1)

    # Variables (all kW over a 1-hour step, so kW == kWh per step)
    m.grid = pyo.Var(m.T, domain=pyo.NonNegativeReals)
    m.gen = pyo.Var(m.T, domain=pyo.NonNegativeReals, bounds=(0, cfg["gen_cap_kw"]))
    m.pv = pyo.Var(m.T, domain=pyo.NonNegativeReals)   # used PV; the rest is curtailed
    m.ch = pyo.Var(m.T, domain=pyo.NonNegativeReals)
    m.dis = pyo.Var(m.T, domain=pyo.NonNegativeReals)
    m.soc = pyo.Var(m.T, domain=pyo.NonNegativeReals)  # kWh stored at END of hour t
    m.unserved = pyo.Var(m.T, domain=pyo.NonNegativeReals)

    p_batt_max = cfg["batt_c_rate"] * batt_kwh
    soc_lo = cfg["batt_soc_min"] * batt_kwh
    soc_hi = cfg["batt_soc_max"] * batt_kwh
    soc0 = cfg["batt_soc_init"] * batt_kwh

    # Limits
    m.grid_lim = pyo.Constraint(m.T, rule=lambda m, t: m.grid[t] <= cfg["grid_cap_kw"] * grid_up[t])
    m.pv_lim = pyo.Constraint(m.T, rule=lambda m, t: m.pv[t] <= pv_kwp * pv_per_kwp[t])
    m.ch_lim = pyo.Constraint(m.T, rule=lambda m, t: m.ch[t] <= p_batt_max)
    m.dis_lim = pyo.Constraint(m.T, rule=lambda m, t: m.dis[t] <= p_batt_max)
    m.soc_lo = pyo.Constraint(m.T, rule=lambda m, t: m.soc[t] >= soc_lo)
    m.soc_hi = pyo.Constraint(m.T, rule=lambda m, t: m.soc[t] <= soc_hi)

    # Battery energy balance
    def soc_rule(m, t):
        prev = soc0 if t == 0 else m.soc[t - 1]
        return m.soc[t] == prev + cfg["batt_eta_ch"] * m.ch[t] - m.dis[t] / cfg["batt_eta_dis"]
    m.soc_dyn = pyo.Constraint(m.T, rule=soc_rule)
    # Cyclic: end the day with at least as much stored as at the start (no free energy)
    m.soc_end = pyo.Constraint(expr=m.soc[HOURS - 1] >= soc0)

    # Power balance: supply == demand + battery charging
    m.balance = pyo.Constraint(
        m.T,
        rule=lambda m, t: m.grid[t] + m.gen[t] + m.pv[t] + m.dis[t] + m.unserved[t] == load[t] + m.ch[t],
    )

    # Objective: operating cost (NGN/day)
    diesel_cost = cfg["diesel_price"] * cfg["diesel_l_per_kwh"]
    m.cost = pyo.Objective(
        expr=sum(
            cfg["grid_tariff"] * m.grid[t]
            + diesel_cost * m.gen[t]
            + cfg["batt_wear_cost"] * m.dis[t]
            + cfg["unserved_penalty"] * m.unserved[t]
            for t in m.T
        ),
        sense=pyo.minimize,
    )
    return m


def solve(pv_kwp, batt_kwh, cfg=CONFIG):
    load, pv1, up = load_profile(), pv_profile(), grid_availability()
    m = build_model(pv_kwp, batt_kwh, load, pv1, up, cfg)
    res = pyo.SolverFactory("appsi_highs").solve(m)
    assert res.solver.termination_condition == pyo.TerminationCondition.optimal, \
        f"not optimal: {res.solver.termination_condition}"

    df = pd.DataFrame({
        "hour": range(HOURS),
        "load_kw": load,
        "grid_kw": [pyo.value(m.grid[t]) for t in m.T],
        "diesel_kw": [pyo.value(m.gen[t]) for t in m.T],
        "pv_kw": [pyo.value(m.pv[t]) for t in m.T],
        "batt_dis_kw": [pyo.value(m.dis[t]) for t in m.T],
        "batt_ch_kw": [pyo.value(m.ch[t]) for t in m.T],
        "soc_kwh": [pyo.value(m.soc[t]) for t in m.T],
        "unserved_kw": [pyo.value(m.unserved[t]) for t in m.T],
        "pv_available_kw": pv_kwp * pv1,
        "grid_up": up,
    })
    return pyo.value(m.cost), df


def summarize(df, cost, cfg=CONFIG):
    return {k: float(v) for k, v in dict(
        cost_ngn=cost,
        grid_kwh=df.grid_kw.sum(),
        diesel_kwh=df.diesel_kw.sum(),
        diesel_litres=df.diesel_kw.sum() * cfg["diesel_l_per_kwh"],
        pv_used_kwh=df.pv_kw.sum(),
        pv_curtailed_kwh=(df.pv_available_kw - df.pv_kw).sum(),
        unserved_kwh=df.unserved_kw.sum(),
        load_kwh=df.load_kw.sum(),
    ).items()}


def check_energy_balance(df, cfg=CONFIG, tol=1e-6):
    """Sanity checks that do not depend on the solver's own constraints being right."""
    supply = df.grid_kw + df.diesel_kw + df.pv_kw + df.batt_dis_kw + df.unserved_kw
    demand = df.load_kw + df.batt_ch_kw
    assert np.allclose(supply, demand, atol=tol), "power balance violated"
    assert (df.grid_kw <= cfg["grid_cap_kw"] * df.grid_up + tol).all(), "grid used during outage"
    assert (df.pv_kw <= df.pv_available_kw + tol).all(), "PV exceeds availability"


if __name__ == "__main__":
    base_cost, base_df = solve(pv_kwp=0, batt_kwh=0)
    check_energy_balance(base_df)
    print("Baseline (grid + diesel only):", {k: round(v, 1) for k, v in summarize(base_df, base_cost).items()})

    cost, df = solve(pv_kwp=100, batt_kwh=200)
    check_energy_balance(df)
    print("PV 100 kWp + 200 kWh battery:", {k: round(v, 1) for k, v in summarize(df, cost).items()})
    print(f"Daily operating saving: NGN {base_cost - cost:,.0f} ({100 * (base_cost - cost) / base_cost:.1f}%)")