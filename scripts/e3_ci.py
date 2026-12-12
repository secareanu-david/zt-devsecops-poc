#!/usr/bin/env python3
"""E3 repeat run (R1, n=10): median, range and 95% bootstrap CI of the median, measured from Azure's event_time.
Usage: python3 scripts/e3_ci.py [folder]   (default data/e3-n10)"""
import csv, glob, json, re, sys, datetime as dt
from pathlib import Path
import numpy as np

D = Path(sys.argv[1] if len(sys.argv) > 1 else "data/e3-n10")

def ts(s):
    s = s.strip().replace("Z", "+00:00")
    s = re.sub(r"\.(\d+)", lambda m: "." + m.group(1)[:6].ljust(6, "0"), s)
    d = dt.datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)

def secs(a, b): return (ts(b) - ts(a)).total_seconds()

rows = []
for p in sorted(D.glob("raw/**/timings.json")):
    j = json.load(open(p))
    if j.get("drift_tasks", 0) < 1 or not j.get("remediated"):
        continue
    rows.append({
        "to_workflow_start": secs(j["event_time"], j["workflow_started"]),
        "to_detect": secs(j["event_time"], j["check_finished"]),
        "to_remediated": secs(j["event_time"], j["remediated"]),
        "apply_and_verify": secs(j["check_finished"], j["remediated"]),
    })
if not rows:
    sys.exit(f"no usable timings.json under {D}/raw")

rng = np.random.default_rng(42)
out = []
print(f"n = {len(rows)} remediation runs from {D}")
print(f"{'metric (s)':20}{'median':>8}{'min':>7}{'max':>7}{'CI95 median':>16}{'mean':>8}{'sd':>7}")
for m in rows[0]:
    x = np.array([r[m] for r in rows])
    boots = np.median(rng.choice(x, (10000, len(x))), axis=1)
    lo, hi = np.percentile(boots, [2.5, 97.5])
    out.append([m, len(x), round(float(np.median(x))), round(float(x.min())), round(float(x.max())), round(float(lo)), round(float(hi)), round(float(x.mean()), 1), round(float(x.std(ddof=1)), 1)])
    print(f"{m:20}{np.median(x):8.0f}{x.min():7.0f}{x.max():7.0f}{f'{lo:.0f}-{hi:.0f}':>16}{x.mean():8.1f}{x.std(ddof=1):7.1f}")
Path("results").mkdir(exist_ok=True)
with open("results/e3-n10-summary.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["metric", "n", "median_s", "min_s", "max_s", "ci95_low_s", "ci95_high_s", "mean_s", "sd_s"])
    w.writerows(out)
print("wrote results/e3-n10-summary.csv")
