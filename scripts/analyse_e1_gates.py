"""E1 gate cost per level. Usage: python scripts/analyse_e1_gates.py"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import kruskal, mannwhitneyu

T = ["run_created", "run_started", "job_started", "job_completed"]
j = pd.read_csv("data/e1-jobs.csv", parse_dates=T)

rows = []
for rid, g in j.groupby("run_id"):
    gates = g[g["job"].str.startswith("gate-") & (g["job_conclusion"] != "skipped")]
    b = g[g["job"] == "build-and-test"]
    if b.empty or b.iloc[0]["job_conclusion"] not in ("success", "cancelled"):
        continue
    if not (gates["job_conclusion"] == "success").all():
        continue
    gd = (gates["job_completed"] - gates["job_started"]).dt.total_seconds()
    rows.append(dict(
        run_id=rid, level=int(g["level"].iloc[0]), head_sha=g["head_sha"].iloc[0],
        to_build_s=(b.iloc[0]["job_started"] - g["job_started"].min()).total_seconds(),
        queue_wait_s=(g["job_started"].min() - b.iloc[0]["run_created"]).total_seconds(),
        gate_compute_s=float(gd.sum()) if len(gd) else 0.0,
        slowest_gate_s=float(gd.max()) if len(gd) else 0.0,
        slowest_gate=gates.loc[gd.idxmax(), "job"] if len(gd) else "none"))
runs = pd.DataFrame(rows).set_index("run_id")
runs.to_csv("data/e1-runs-derived.csv")

print("Valid runs per level:", runs.groupby("level").size().to_dict())
print("Commits measured (must be 1):", list(runs["head_sha"].unique()))
print("Queue wait before the run started (s):", runs["queue_wait_s"].describe().round(1).to_dict())

def holm(p):
    p = np.asarray(p); m = len(p); adj = np.empty(m); run = 0.0
    for rank, i in enumerate(np.argsort(p)):
        run = max(run, min(1.0, (m - rank) * p[i])); adj[i] = run
    return adj

levels = sorted(runs["level"].unique())
s = runs.groupby("level")["to_build_s"].describe(percentiles=[.25, .5, .75])[["count", "min", "25%", "50%", "75%", "max"]]
s.columns = ["n", "min", "q1", "median", "q3", "max"]
s["iqr"] = s["q3"] - s["q1"]
s["added_vs_L0"] = s["median"] - s.loc[levels[0], "median"]
s["step_vs_prev"] = s["median"].diff()
print("\n=== Gate cost: seconds from first job start to build start ===")
print(s.round(1).to_string()); s.round(1).to_csv("data/e1-summary.csv")

h, p = kruskal(*[runs.loc[runs.level == l, "to_build_s"] for l in levels])
print(f"\nKruskal-Wallis: H={h:.2f}, p={p:.4g}")
pairs, ps = [], []
for a, b2 in zip(levels[:-1], levels[1:]):
    _, pv = mannwhitneyu(runs.loc[runs.level == a, "to_build_s"], runs.loc[runs.level == b2, "to_build_s"])
    pairs.append(f"L{a} vs L{b2}"); ps.append(pv)
for pair, raw, adj in zip(pairs, ps, holm(ps)):
    print(f"  {pair}: p={raw:.4g}, Holm-adjusted p={adj:.4g}")

par = runs.groupby("level")[["gate_compute_s", "slowest_gate_s", "to_build_s"]].median()
par["wall_added_vs_L0"] = par["to_build_s"] - par.loc[levels[0], "to_build_s"]
par["slowest_gate"] = runs.groupby("level")["slowest_gate"].agg(lambda x: x.mode().iat[0])
print("\n=== Parallel gates: sum of gate times vs wall-clock added (medians, s) ===")
print(par.round(1).to_string()); par.round(1).to_csv("data/e1-parallel.csv")

fig, ax = plt.subplots(figsize=(6, 4))
ax.boxplot([runs.loc[runs.level == l, "to_build_s"] for l in levels])
ax.set_xticks(range(1, len(levels) + 1), [f"L{l}" for l in levels])
ax.set_xlabel("Gate level"); ax.set_ylabel("Seconds from first job start to build start")
ax.grid(axis="y", alpha=0.3); fig.tight_layout(); fig.savefig("data/e1-gate-cost.png", dpi=200)
print("\nSaved data/e1-gate-cost.png")
