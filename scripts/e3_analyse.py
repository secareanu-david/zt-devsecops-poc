#!/usr/bin/env python3
"""E3 analysis. Primary metrics are measured from Azure's event_time, so they do not depend on the local clock."""
import csv, statistics as st, datetime as dt, collections
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

def ts(s):
    s = s.rstrip("Z")
    if "." in s:
        a, b = s.split("."); s = a + "." + b[:6].ljust(6, "0")
    return dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc)

M = ["to_workflow_start", "to_detect", "to_remediated", "apply_and_verify"]
rows = list(csv.DictReader(open("data/e3/runs.csv")))
d = collections.defaultdict(lambda: collections.defaultdict(list))
bad = collections.Counter()
for r in rows:
    if r["outcome"] != "ok":
        bad[(r["scenario"], r["outcome"])] += 1; continue
    ev = ts(r["event_time"]); s = r["scenario"]
    ws, cf, rm = ts(r["workflow_started"]), ts(r["check_finished"]), ts(r["remediated"])
    for key, v in [("to_workflow_start", ws - ev), ("to_detect", cf - ev), ("to_remediated", rm - ev),
                   ("apply_and_verify", rm - cf), ("t0_to_event", ev - ts(r["t0"]))]:
        d[s][key].append(v.total_seconds())

def fmt(v): return f"{st.median(v):5.0f} ({min(v):.0f}-{max(v):.0f})"
out = [["scenario", "n", "metric", "median_s", "min_s", "max_s"]]
print("Seconds, median (min-max), measured from Azure event_time")
print(f"{'scen':5}{'n':>3}" + "".join(f"{m:>22}" for m in M))
for s in sorted(d):
    print(f"{s:5}{len(d[s]['to_remediated']):>3}" + "".join(f"{fmt(d[s][m]):>22}" for m in M))
    for m in M + ["t0_to_event"]:
        v = d[s][m]; out.append([s, len(v), m, round(st.median(v), 1), round(min(v), 1), round(max(v), 1)])
pool = {m: [x for s in d for x in d[s][m]] for m in M}
if pool["to_remediated"]:
    print(f"{'all':5}{len(pool['to_remediated']):>3}" + "".join(f"{fmt(pool[m]):>22}" for m in M))
    for m in M:
        v = pool[m]; out.append(["all", len(v), m, round(st.median(v), 1), round(min(v), 1), round(max(v), 1)])
csv.writer(open("data/e3/e3-summary.csv", "w", newline="")).writerows(out)
t0e = [x for s in d for x in d[s]["t0_to_event"]]
if t0e:
    print(f"\nInjection to Azure event (depends on local clock, caveat): median {st.median(t0e):.1f}s ({min(t0e):.1f} to {max(t0e):.1f})")
print("Not ok:", dict(bad) or "none")
fig, ax = plt.subplots(figsize=(7, 4))
ss = sorted(d)
ax.boxplot([d[s]["to_remediated"] for s in ss]); ax.set_xticklabels(ss)
ax.set_ylabel("seconds from Azure event to verified remediation"); ax.set_xlabel("scenario")
ax.set_title("E3: time to remediation"); fig.tight_layout(); fig.savefig("data/e3/e3-time-to-remediation.png", dpi=150)
