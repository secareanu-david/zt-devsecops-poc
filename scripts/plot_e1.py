"""E1 labelled plot. Usage: python scripts/plot_e1.py"""
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

r = pd.read_csv("data/e1-runs-derived.csv")
labels = ["L0\nno gates", "L1\n+ secrets", "L2\n+ SAST", "L3\n+ SCA", "L4\n+ IaC", "L5\n+ DAST"]
data = [r.loc[r["level"] == l, "to_build_s"] for l in range(6)]

fig, ax = plt.subplots(figsize=(8, 4.5))
ax.boxplot(data, medianprops=dict(color="tab:orange", linewidth=2))
ax.set_xticks(range(1, 7), labels)
for i, d in enumerate(data, start=1):
    ax.text(i + 0.33, d.median(), f"{d.median():.1f}", va="center", fontsize=9)
ax.set_ylabel("Seconds from first job start to build start")
ax.set_xlabel("Cumulative gate level")
ax.set_title("Gate cost per level (n = 20 runs per level)")
ax.grid(axis="y", alpha=0.3)
fig.tight_layout()
fig.savefig("data/e1-gate-cost-labelled.png", dpi=200)
print("Saved data/e1-gate-cost-labelled.png")
