"""How the optimal PV/battery size changes with diesel price and equipment cost."""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from microgrid_dispatch import CONFIG
from microgrid_sizing import solve_sizing, INVEST

OUT = "outputs"
os.makedirs(OUT, exist_ok=True)

diesel_prices = [600, 800, 1000, 1300, 1600, 2000]     # NGN per litre
capex_mults = [0.5, 1.0, 1.5]                          # multiplier on PV and battery cost

rows = []
for mult in capex_mults:
    inv = {**INVEST,
           "pv_cost_per_kwp": INVEST["pv_cost_per_kwp"] * mult,
           "batt_cost_per_kwh": INVEST["batt_cost_per_kwh"] * mult}
    for dp in diesel_prices:
        r = solve_sizing(cfg={**CONFIG, "diesel_price": float(dp)}, inv=inv)
        rows.append(dict(capex_mult=mult, diesel_price=dp, **r))
df = pd.DataFrame(rows)
df.to_csv(f"{OUT}/sizing_sensitivity.csv", index=False)
print(df[["capex_mult", "diesel_price", "pv_kwp", "batt_kwh", "diesel_litres", "total"]]
      .round(1).to_string(index=False))

fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2), sharex=True)
for mult, c in zip(capex_mults, ["#3a9d6e", "#3b6ea5", "#c0392b"]):
    d = df[df.capex_mult == mult]
    a1.plot(d.diesel_price, d.pv_kwp, marker="o", color=c, label=f"capex x{mult}")
    a2.plot(d.diesel_price, d.batt_kwh, marker="o", color=c, label=f"capex x{mult}")
a1.set_title("Optimal PV size"); a1.set_ylabel("kWp")
a2.set_title("Optimal battery size"); a2.set_ylabel("kWh")
for a in (a1, a2):
    a.set_xlabel("Diesel price (NGN/litre)"); a.grid(alpha=0.3); a.legend(fontsize=8)
fig.suptitle("Optimal sizing vs. diesel price and equipment cost (PLACEHOLDER INPUTS)", fontsize=10)
fig.tight_layout()
fig.savefig(f"{OUT}/sizing_sensitivity.png", dpi=160)
print("saved")