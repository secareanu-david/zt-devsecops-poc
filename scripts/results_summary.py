#!/usr/bin/env python3
"""Summaries for E3-slow, E4 and E5 plus results/INDEX.md, all built from data/. Usage: python3 scripts/results_summary.py"""
import csv, glob, json, re, datetime as dt
from pathlib import Path

R = Path("results"); R.mkdir(exist_ok=True)

def ts(s):
    s = s.strip().replace("Z", "+00:00")
    s = re.sub(r"\.(\d+)", lambda m: "." + m.group(1)[:6].ljust(6, "0"), s)
    d = dt.datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)

def write(name, header, rows):
    with open(R / name, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)
    print(f"wrote results/{name} ({len(rows)} rows)")

def e3slow():
    d = Path("data/e3-slow")
    inj = {r[0]: ts(r[1]) for r in csv.reader(open(d / "injections.csv")) if len(r) > 1 and r[0] in ("R1", "R4")}
    rows = []
    for line in open(d / "policy-history.tsv"):
        f = line.rstrip("\n").split("\t")
        if len(f) >= 3 and f[2] == "NonCompliant":
            sc = {"zt-app-https": "R1", "zt-st-public": "R4"}.get(f[1])
            if sc and not any(r[0] == "Azure Policy (Audit)" and r[1] == sc for r in rows):
                rows.append(["Azure Policy (Audit)", sc, round((ts(f[0]) - inj[sc]).total_seconds())])
    first = {}
    for line in open(d / "defender-export.tsv"):
        f = line.rstrip("\n").split("\t")
        if len(f) >= 3 and "Unhealthy" in f:
            sc = "R1" if "HTTPS" in f[0] else "R4" if "public access" in f[0] else None
            t = ts(f[-1])
            if sc and (sc not in first or t < first[sc]):
                first[sc] = t
    for sc, t in sorted(first.items()):
        rows.append(["Defender CSPM export", sc, round((t - inj[sc]).total_seconds())])
    for p in sorted(glob.glob(str(d / "raw-*/timings.json"))):
        j = json.load(open(p))
        if j.get("drift_tasks", 0) >= 1 and j.get("remediated"):
            for sc in ("R1", "R4"):
                rows.append(["Scheduled safety net (fix)", sc, round((ts(j["remediated"]) - inj[sc]).total_seconds())])
    write("e3-slow-summary.csv", ["detector", "scenario", "seconds_after_injection"], rows)

def e4():
    rows = list(csv.DictReader(open("data/e4/runs.csv")))
    cols = list(rows[0].keys())
    sc = next((c for c in cols if "scen" in c.lower()), cols[0])
    oc = next((c for c in cols if any(k in c.lower() for k in ("outcome", "status", "result"))), None)
    if oc is None:
        print("E4: no outcome column in", cols); return
    cnt = {}
    for r in rows:
        cnt[(r[sc], r[oc])] = cnt.get((r[sc], r[oc]), 0) + 1
    write("e4-summary.csv", ["scenario", "outcome", "count"], [[a, b, n] for (a, b), n in sorted(cnt.items())])
    out = []
    for q in sorted(glob.glob("data/e4/raw/*/timings.json")):
        j = json.load(open(q))
        if j.get("event_time") and j.get("remediated"):
            out.append([Path(q).parent.name, round((ts(j["remediated"]) - ts(j["event_time"])).total_seconds())])
    if out:
        write("e4-remediated.csv", ["run", "seconds_event_to_remediated"], out)

def parse_snapshot(p):
    on, h, u = False, [], []
    for line in open(p):
        if line.startswith("== Defender"):
            on = True; continue
        m = re.match(r"(Healthy|Unhealthy)\s+(.*\S)", line.strip()) if on else None
        if m: (h if m.group(1) == "Healthy" else u).append(m.group(2))
    return h, u

def e5():
    base = sorted(glob.glob("data/e5/rg-zt-baseline-*.txt"))
    app = sorted(glob.glob("data/e5/rg-zt-app-*.txt"))
    rows = []
    if base: rows.append(("baseline (defaults)", base[-1]))
    if app: rows.append(("hardened, clean start", app[0]))
    if len(app) > 1: rows.append(("hardened, after drift (Defender lag)", app[-1]))
    out = []
    for label, p in rows:
        h, u = parse_snapshot(p)
        out.append([label, Path(p).name, len(h), len(u), "; ".join(sorted(u))])
    write("e5-summary.csv", ["group", "snapshot", "healthy", "unhealthy", "unhealthy_assessments"], out)
    for p in sorted(glob.glob("data/e5/secure-score-*.json")):
        j = json.load(open(p)); print(f"Secure Score {Path(p).name}: {j.get('current')}/{j.get('max')} ({j.get('percentage')})")

def index():
    spec = [
        ("E1 gate cost and velocity", "scripts/analyse_e1_gates.py, scripts/plot_e1.py", ["data/e1-jobs.csv", "data/e1-runs.csv"], ["data/e1-summary.csv", "data/e1-parallel.csv", "data/e1-gate-cost.png", "data/e1-gate-cost-labelled.png"]),
        ("E2 detection matrix", "scripts/e2_analyse.py", ["data/e2/prs.csv", "data/e2/local.csv", "data/e2/gates.csv", "data/e2/planted-lines.csv"], ["data/e2/e2-matrix.csv", "data/e2/e2-findings.tsv"]),
        ("E3 time to remediation", "scripts/e3_analyse.py", ["data/e3/runs.csv", "data/e3/clock-offset.txt"], ["data/e3/e3-summary.csv", "data/e3/e3-time-to-remediation.png"]),
        ("E3 slow detectors", "scripts/results_summary.py", ["data/e3-slow/injections.csv", "data/e3-slow/policy-history.tsv", "data/e3-slow/defender-export.tsv", "data/e3-slow/writes.tsv"], ["results/e3-slow-summary.csv"]),
        ("E4 prevention (Deny)", "scripts/results_summary.py", ["data/e4/runs.csv", "data/e4/refusals-sanitized.txt", "data/e4-deny-assigned.txt"], ["results/e4-summary.csv"]),
        ("E5 baseline vs hardened", "scripts/results_summary.py", ["data/e5/baseline-created.txt"], ["results/e5-summary.csv"]),
    ]
    mark = lambda f: ("yes " if Path(f).exists() else "MISSING ") + f
    L = ["# Results index", "", "Every number in chapters 6 and 7 comes from one of the output files below. Rebuild them with `scripts/reproduce-results.sh`.", ""]
    for name, script, ins, outs in spec:
        L += [f"## {name}", f"- Script: `{script}`", "- Raw inputs: " + ", ".join(f"`{mark(f)}`" for f in ins), "- Outputs: " + ", ".join(f"`{mark(f)}`" for f in outs), ""]
    (R / "INDEX.md").write_text("\n".join(L))
    print("wrote results/INDEX.md")

for fn in (e3slow, e4, e5, index):
    try: fn()
    except Exception as e: print(f"{fn.__name__} FAILED: {type(e).__name__}: {e}")
