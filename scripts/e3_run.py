#!/usr/bin/env python3
"""E3: inject drift, wait for the event-driven remediation run, record timings."""
import argparse, csv, datetime as dt, glob, json, os, subprocess, sys, time, urllib.request, email.utils

SUFFIX = os.environ.get("SUFFIX", "ds2003")
RG = "rg-zt-app"
APP, ST, CA = f"app-zt-{SUFFIX}", f"stzt{SUFFIX}", f"ca-zt-{SUFFIX}"
CMDS = {
    "R1": ["az", "webapp", "update", "-g", RG, "-n", APP, "--https-only", "false"],
    "R2": ["az", "webapp", "config", "set", "-g", RG, "-n", APP, "--min-tls-version", "1.0"],
    "R3": ["az", "webapp", "config", "set", "-g", RG, "-n", APP, "--ftps-state", "AllAllowed"],
    "R4": ["az", "storage", "account", "update", "-g", RG, "-n", ST, "--allow-blob-public-access", "true"],
    "R5": ["az", "storage", "account", "update", "-g", RG, "-n", ST, "--https-only", "false"],
    "R6": ["az", "containerapp", "ingress", "update", "-g", RG, "-n", CA, "--allow-insecure", "true"],
}
OUT = os.environ.get("E_OUT", "data/e3")
FIELDS = ["scenario", "rep", "t0", "result", "run_id", "event_time", "workflow_started",
          "check_finished", "remediated", "drift_tasks", "outcome"]


def ts(s):
    s = s.rstrip("Z")
    if "." in s:
        a, b = s.split(".")
        s = a + "." + b[:6].ljust(6, "0")
    return dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc)


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def clock_offset():
    try:
        r = urllib.request.urlopen(urllib.request.Request("https://api.github.com", method="HEAD"), timeout=10)
        remote = email.utils.parsedate_to_datetime(r.headers["Date"])
        return (dt.datetime.now(dt.timezone.utc) - remote).total_seconds()
    except Exception as e:
        return None


def load_timings(run_id):
    d = f"{OUT}/raw/{run_id}"
    sh(["gh", "run", "download", str(run_id), "-n", "remediation-evidence", "-D", d])
    hits = glob.glob(f"{d}/**/timings.json", recursive=True)
    return json.load(open(hits[0])) if hits else None


def wait_for(t0, seen, limit):
    end = time.time() + limit
    while time.time() < end:
        r = sh(["gh", "run", "list", "--workflow", "remediate.yml", "--limit", "20",
                "--json", "databaseId,createdAt,status,conclusion,event"])
        try:
            runs = json.loads(r.stdout or "[]")
        except ValueError:
            runs = []
        runs = [x for x in runs if x["event"] == "repository_dispatch" and ts(x["createdAt"]) >= t0 - dt.timedelta(seconds=60)]
        for x in sorted(runs, key=lambda y: y["createdAt"]):
            rid = x["databaseId"]
            if rid in seen or x["status"] != "completed":
                continue
            seen.add(rid)
            tj = load_timings(rid)
            if tj and tj.get("remediated") and (tj.get("drift_tasks") or 0) >= 1 \
                    and tj.get("event_time") and ts(tj["event_time"]) >= t0 - dt.timedelta(seconds=60):
                return rid, tj, "ok"
            if x["conclusion"] not in ("success", "cancelled"):
                return rid, tj, "run_" + str(x["conclusion"])
        time.sleep(10)
    return None, None, "timeout"


def idle_wait(seen, quiet=30):
    """Wait until no remediation run is active for `quiet` seconds, and mark all existing runs as seen."""
    since = None
    while True:
        r = sh(["gh", "run", "list", "--workflow", "remediate.yml", "--limit", "20", "--json", "databaseId,status"])
        try:
            runs = json.loads(r.stdout or "[]")
        except ValueError:
            runs = []
        if any(x["status"] != "completed" for x in runs):
            since = None
        else:
            since = since or time.time()
            if time.time() - since >= quiet:
                seen.update(x["databaseId"] for x in runs)
                return
        time.sleep(10)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--scen", default="R1,R2,R3,R4,R5,R6")
    ap.add_argument("--settle", type=int, default=45)
    ap.add_argument("--limit", type=int, default=900)
    a = ap.parse_args()
    scen = a.scen.split(",")
    os.makedirs(f"{OUT}/raw", exist_ok=True)
    off = clock_offset()
    print(f"clock offset vs GitHub: {off if off is None else round(off, 1)} s (positive = your clock is ahead)")
    open(f"{OUT}/clock-offset.txt", "a").write(dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + f"Z {off}\n")
    path = f"{OUT}/runs.csv"
    done = set()
    if os.path.exists(path):
        done = {(r["scenario"], int(r["rep"])) for r in csv.DictReader(open(path))}
    new = not os.path.exists(path)
    f = open(path, "a", newline="")
    w = csv.DictWriter(f, FIELDS)
    if new:
        w.writeheader()
    todo = [(s, i) for i in range(1, a.n + 1) for s in scen if (s, i) not in done]
    seen, started = set(), time.time()
    for k, (s, i) in enumerate(todo, 1):
        if os.path.exists(f"{OUT}/stop"):
            print("stop file found, stopping"); break
        idle_wait(seen)
        t0 = dt.datetime.now(dt.timezone.utc)
        res = sh(CMDS[s] + ["--output", "none"])
        row = {"scenario": s, "rep": i, "t0": t0.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
               "result": "applied" if res.returncode == 0 else "refused"}
        if res.returncode != 0:
            row["outcome"] = "refused_by_policy" if "RequestDisallowedByPolicy" in res.stderr else "refused_other"
            open(f"{OUT}/refusals.log", "a").write(f"=== {s}#{i}\n{res.stderr}\n")
            print(f"[{k}/{len(todo)}] {s}#{i} refused: {res.stderr.strip()[:120]}")
        else:
            rid, tj, outcome = wait_for(t0, seen, a.limit)
            row.update(run_id=rid or "", outcome=outcome)
            if tj:
                row.update({c: tj.get(c, "") for c in
                            ["event_time", "workflow_started", "check_finished", "remediated", "drift_tasks"]})
            el = time.time() - started
            eta = el / k * (len(todo) - k) / 60
            tr = (ts(tj["remediated"]) - t0).total_seconds() if tj and tj.get("remediated") else float("nan")
            print(f"[{k}/{len(todo)}] {s}#{i} {outcome} remediated after {tr:.0f}s, ETA {eta:.0f} min")
            time.sleep(a.settle)
        w.writerow(row); f.flush()
    print("Finished. Results in", path)


main()
