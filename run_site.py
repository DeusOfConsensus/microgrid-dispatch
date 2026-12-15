"""Base case plots and sensitivity for the hostel site (run: python run_site.py)."""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from microgrid_site import solve_site, check_balance, SITE_CFG, SITE_INV
from site_inputs import make_days, load_by_appliance, SITE

OUT = "outputs"
os.makedirs(OUT, exist_ok=True)


def ext(a):
    """Repeat the last value so a step plot draws hour h over [h, h+1)."""
    a = np.asarray(a, dtype=float)
    return np.append(a, a[-1])


X = np.arange(25)
days = make_days()
src = days[0]["solar_source"]
tag = f"solar: {src}; load estimated; grid hours assumed"

# --- Figure 1: estimated load by appliance -----------------------------------
la = load_by_appliance()
fig, ax = plt.subplots(figsize=(9, 4.2))
ax.stackplot(X, *[ext(la[c]) for c in la.columns], labels=la.columns, step="post")
ax.set_xlim(0, 24); ax.set_xticks(range(0, 25, 3))
ax.set_xlabel("Hour of day"); ax.set_ylabel("Demand (kW)")
ax.set_title(f"Estimated hostel load by appliance, {la.sum(axis=1).sum():.1f} kWh/day (ESTIMATE)")
ax.legend(fontsize=7, ncol=2, loc="upper left")
fig.tight_layout(); fig.savefig(f"{OUT}/site_load.png", dpi=160); plt.close(fig)

# --- Base case ---------------------------------------------------------------
base = solve_site(days, fixed=(0.0, 0.0))
best = solve_site(days)
check_balance(base); check_balance(best)

# --- Figure 2: dispatch on a dry and a peak-rains day ------------------------
fig, axes = plt.subplots(2, 2, figsize=(11, 6.5), sharex=True, gridspec_kw={"height_ratios": [3, 1.3]})
colors = ["#e8b923", "#3b6ea5", "#8a8a8a", "#3a9d6e", "#c0392b"]
labels = ["PV", "Grid", "Diesel", "Battery discharge", "Unserved"]
for col, name in enumerate(["dry", "peak_rains"]):
    df = best["dispatch"][name]
    a, b = axes[0, col], axes[1, col]
    a.stackplot(X, ext(df.pv_kw), ext(df.grid_kw), ext(df.diesel_kw), ext(df.batt_dis_kw), ext(df.unserved_kw),
                labels=labels, colors=colors, step="post", alpha=0.9)
    a.step(X, ext(df.load_kw + df.batt_ch_kw), where="post", color="black", lw=1.5, label="Load + charging")
    a.set_title(f"{name.replace('_', ' ')} day"); a.set_ylabel("kW"); a.set_xlim(0, 24)
    b.bar(df.hour, df.soc_kwh, width=1.0, align="edge", color="#3a9d6e")
    b.set_ylabel("Battery kWh (end of hour)"); b.set_xlabel("Hour of day"); b.set_xticks(range(0, 25, 3))
fig.suptitle(f"Optimal dispatch: PV {best['pv_kwp']:.1f} kWp, battery {best['batt_kwh']:.1f} kWh ({tag})", fontsize=10)
h, l = axes[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=6, fontsize=8, frameon=False)
fig.tight_layout(rect=(0, 0.05, 1, 1)); fig.savefig(f"{OUT}/site_dispatch.png", dpi=160); plt.close(fig)

# --- Sensitivity ---------------------------------------------------------------
rows = []


def run(label, **kw):
    cfg = {**SITE_CFG, **kw.get("cfg", {})}
    inv = {**SITE_INV, **kw.get("inv", {})}
    d = make_days(kw.get("supply_hours", 10))
    b0 = solve_site(d, cfg=cfg, inv=inv, fixed=(0.0, 0.0))
    r = solve_site(d, cfg=cfg, inv=inv)
    rows.append(dict(case=label, pv_kwp=r["pv_kwp"], batt_kwh=r["batt_kwh"],
                     total_m=r["annual_total"] / 1e6, baseline_m=b0["annual_total"] / 1e6,
                     benefit_m=(b0["annual_total"] - r["annual_total"]) / 1e6,
                     diesel_l=r["diesel_litres_yr"], baseline_diesel_l=b0["diesel_litres_yr"]))
    return rows[-1]


bands = {"Band D 36": 36.49, "Band C 54": 53.78, "Band A 210": 209.5}
diesels = [900, 1400, 2000]
for bn, bt in bands.items():
    for dp in diesels:
        r = run(f"tariff {bn} | diesel {dp}", cfg=dict(grid_tariff=bt, diesel_price=float(dp)))
        r.update(group="tariff_diesel", tariff=bn, diesel_price=dp)
for h in [4, 6, 8, 10, 14, 18, 22]:
    r = run(f"supply {h} h/day", supply_hours=h); r.update(group="supply", supply_hours=h)
for mult in [0.5, 0.75, 1.0, 1.5]:
    r = run(f"capex x{mult}", inv=dict(pv_cost_per_kwp=SITE_INV["pv_cost_per_kwp"] * mult,
                                        batt_cost_per_kwh=SITE_INV["batt_cost_per_kwh"] * mult))
    r.update(group="capex", capex_mult=mult)
sens = pd.DataFrame(rows)
sens.to_csv(f"{OUT}/site_sensitivity.csv", index=False)
pd.set_option("display.width", 200)
print(f"BASE: no investment {base['annual_total'] / 1e6:.2f} M/yr -> optimal {best['annual_total'] / 1e6:.2f} M/yr "
      f"(PV {best['pv_kwp']:.1f} kWp, battery {best['batt_kwh']:.1f} kWh)")
print(sens[["case", "pv_kwp", "batt_kwh", "benefit_m", "diesel_l"]].round(2).to_string(index=False))

# --- Figure 3 ----------------------------------------------------------------------
fig, (a1, a2, a3) = plt.subplots(1, 3, figsize=(13, 4.2))
s = sens[sens.group == "supply"]
a1.plot(s.supply_hours, s.pv_kwp, "o-", color="#e8b923", label="PV (kWp)")
a1.plot(s.supply_hours, s.batt_kwh, "o-", color="#3a9d6e", label="Battery (kWh)")
a1.set_xlabel("Grid supply (hours/day)"); a1.set_title("Optimal size vs. grid hours"); a1.legend(); a1.grid(alpha=.3)
for bn, c, ls, ms in zip(bands, ["#3a9d6e", "#3b6ea5", "#c0392b"], ["-", "--", "-"], [10, 6, 6]):
    t = sens[(sens.group == "tariff_diesel") & (sens.tariff == bn)]
    a2.plot(t.diesel_price, t.pv_kwp, marker="o", ls=ls, ms=ms, color=c, label=bn)
    a3.plot(t.diesel_price, t.batt_kwh, marker="o", ls=ls, ms=ms, color=c, label=bn)
a2.set_title("Optimal PV (kWp) vs. diesel price"); a3.set_title("Optimal battery (kWh) vs. diesel price")
for a in (a2, a3):
    a.set_xlabel("Diesel (NGN/litre)"); a.legend(fontsize=8); a.grid(alpha=.3)
fig.suptitle(f"Hostel sizing sensitivity ({tag})", fontsize=10)
fig.tight_layout(); fig.savefig(f"{OUT}/site_sensitivity.png", dpi=160); plt.close(fig)
print("saved figures and csv to", OUT)