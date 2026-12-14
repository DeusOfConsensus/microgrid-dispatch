"""Sweep PV and battery sizes, then plot one representative day. Uses microgrid_dispatch.py."""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from microgrid_dispatch import solve, summarize, check_energy_balance, HOURS

OUT = "outputs"
os.makedirs(OUT, exist_ok=True)

# --- Sweep -----------------------------------------------------------------
pv_sizes = [0, 25, 50, 75, 100, 150, 200]
batt_sizes = [0, 50, 100, 200, 300, 400]
rows = []
for pv in pv_sizes:
    for b in batt_sizes:
        cost, df = solve(pv, b)
        check_energy_balance(df)
        s = summarize(df, cost)
        rows.append(dict(pv_kwp=pv, batt_kwh=b, **s))
sweep = pd.DataFrame(rows)
sweep.to_csv(f"{OUT}/sweep_results.csv", index=False)

base = sweep[(sweep.pv_kwp == 0) & (sweep.batt_kwh == 0)].cost_ngn.iloc[0]
sweep["saving_ngn_day"] = base - sweep.cost_ngn

# Monotonicity sanity check: more capacity can never raise optimal operating cost
for pv in pv_sizes:
    c = sweep[sweep.pv_kwp == pv].sort_values("batt_kwh").cost_ngn.values
    assert (np.diff(c) <= 1e-4).all(), f"cost rose with battery size at PV={pv}"
for b in batt_sizes:
    c = sweep[sweep.batt_kwh == b].sort_values("pv_kwp").cost_ngn.values
    assert (np.diff(c) <= 1e-4).all(), f"cost rose with PV size at battery={b}"
print("Monotonicity check passed")

print(sweep.pivot(index="pv_kwp", columns="batt_kwh", values="saving_ngn_day").round(0).to_string())

# --- Heatmap ---------------------------------------------------------------
piv = sweep.pivot(index="pv_kwp", columns="batt_kwh", values="saving_ngn_day") / 1000
fig, ax = plt.subplots(figsize=(7, 4.6))
im = ax.imshow(piv.values, origin="lower", cmap="viridis", aspect="auto")
ax.set_xticks(range(len(batt_sizes)), batt_sizes)
ax.set_yticks(range(len(pv_sizes)), pv_sizes)
ax.set_xlabel("Battery capacity (kWh)")
ax.set_ylabel("PV size (kWp)")
ax.set_title("Daily operating-cost saving vs. grid + diesel only (NGN thousand)\nPLACEHOLDER INPUTS")
for i in range(piv.shape[0]):
    for j in range(piv.shape[1]):
        ax.text(j, i, f"{piv.values[i, j]:.0f}", ha="center", va="center", color="white", fontsize=8)
fig.colorbar(im, ax=ax, label="NGN thousand / day")
fig.tight_layout()
fig.savefig(f"{OUT}/saving_heatmap.png", dpi=160)
plt.close(fig)

# --- One-day dispatch plot -------------------------------------------------
cost, df = solve(100, 200)
fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 6.5), sharex=True, gridspec_kw={"height_ratios": [3, 1.4]})
h = df.hour.values
stack = [df.pv_kw, df.grid_kw, df.diesel_kw, df.batt_dis_kw, df.unserved_kw]
labels = ["PV", "Grid", "Diesel", "Battery discharge", "Unserved"]
colors = ["#e8b923", "#3b6ea5", "#8a8a8a", "#3a9d6e", "#c0392b"]
a1.stackplot(h, *stack, labels=labels, colors=colors, step="mid", alpha=0.9)
a1.step(h, df.load_kw + df.batt_ch_kw, where="mid", color="black", lw=1.6, label="Load + battery charging")
a1.set_ylabel("Power (kW)")
a1.set_title("Optimal dispatch: PV 100 kWp + 200 kWh battery (placeholder inputs)")
a1.legend(ncol=3, fontsize=8, loc="upper left")
a2.bar(h, df.soc_kwh, color="#3a9d6e", width=0.8)
a2.axhline(0.2 * 200, color="red", ls="--", lw=1, label="Min SOC")
a2.set_ylabel("Battery SOC (kWh)")
a2.set_xlabel("Hour of day")
a2.legend(fontsize=8)
fig.tight_layout()
fig.savefig(f"{OUT}/dispatch_day.png", dpi=160)
plt.close(fig)
df.to_csv(f"{OUT}/dispatch_day.csv", index=False)
print("Saved outputs to", OUT)