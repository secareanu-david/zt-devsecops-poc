#!/usr/bin/env python3
"""E2 analysis. Usage: python3 scripts/e2_analyse.py"""
import csv, json, re, subprocess
from collections import Counter
from pathlib import Path

OUT, RAW = Path("data/e2"), Path("data/e2-raw")
prs = {r["branch"]: r for r in csv.DictReader(open(OUT / "prs.csv"))}
local = list(csv.DictReader(open(OUT / "local.csv")))
planted = {r["plant"]: r for r in csv.DictReader(open(OUT / "planted-lines.csv"))}
gates = {}
for row in csv.reader(open(OUT / "gates.csv")):
    if row and row[0] != "branch":
        gates[(row[0], row[1])] = (row[2], row[3] if len(row) > 3 else "")
MASK = re.compile(r"ghp_[A-Za-z0-9]{36}")

def bdir(b): return RAW / b.replace("/", "_")

def extract(b):
    d, F, unknown = bdir(b), [], []
    p = d / "codeql-alerts.tsv"
    if p.exists():
        for ln in p.read_text().splitlines():
            x = ln.split("\t")
            if len(x) >= 4: F.append(("codeql", x[0], x[1], x[2], x[3]))
    art = d / "artifacts"
    for f in (sorted(art.rglob("*.json")) if art.exists() else []):
        n0 = len(F)
        try:
            j = json.loads(f.read_text(errors="ignore"))
            for it in (j if isinstance(j, list) else [j]):
                if not isinstance(it, dict): continue
                l = {str(k).lower(): v for k, v in it.items()}
                if ("ruleid" in l or "rule_id" in l) and ("file" in l or "path" in l):
                    F.append(("betterleaks", l.get("ruleid") or l.get("rule_id"), "", l.get("file") or l.get("path"), str(l.get("startline") or l.get("start_line") or "")))
                elif "queries" in l:
                    for q in l["queries"] or []:
                        for fl in q.get("files") or []:
                            F.append(("kics", q.get("query_name", ""), q.get("severity", ""), fl.get("file_name", ""), str(fl.get("line", ""))))
                elif isinstance(l.get("results"), list):
                    for r in l["results"]:
                        for v in r.get("Vulnerabilities") or []:
                            F.append(("trivy", v.get("VulnerabilityID", ""), v.get("Severity", ""), v.get("PkgName", ""), v.get("InstalledVersion", "")))
                elif isinstance(l.get("results"), dict):
                    for c in l["results"].get("failed_checks") or []:
                        F.append(("checkov", c.get("check_id", ""), c.get("severity") or "", c.get("file_path", ""), str((c.get("file_line_range") or [""])[0])))
                elif isinstance(l.get("vulnerabilities"), dict):
                    for name, v in l["vulnerabilities"].items():
                        F.append(("npm-audit", name, (v or {}).get("severity", ""), name, ""))
                elif "site" in l:
                    for s in l["site"] or []:
                        for a in s.get("alerts") or []:
                            F.append(("zap", a.get("pluginid", ""), a.get("riskdesc", ""), a.get("alert", ""), ""))
                elif "runs" in l:
                    for r in l["runs"] or []:
                        tool = (r.get("tool") or {}).get("driver", {}).get("name", "sarif")
                        for res in r.get("results") or []:
                            loc = ((res.get("locations") or [{}])[0]).get("physicalLocation", {})
                            F.append((tool, res.get("ruleId", ""), res.get("level", ""), loc.get("artifactLocation", {}).get("uri", ""), str(loc.get("region", {}).get("startLine", ""))))
        except Exception as e:
            unknown.append(f"{f.relative_to(RAW)} (error: {e})"); continue
        if len(F) == n0: unknown.append(str(f.relative_to(RAW)) + " (no findings or not recognised)")
    return F, unknown

FIND = {b: extract(b) for b in prs}

def log_hits(b, pat):
    p = bdir(b) / "run.log"; hits = {}
    if not pat or not p.exists(): return hits
    rx = re.compile(pat)
    for ln in p.read_text(errors="ignore").splitlines():
        if rx.search(ln):
            parts = ln.split("\t", 2)
            key = (parts[0], parts[1]) if len(parts) == 3 else ("?", "?")
            hits.setdefault(key, MASK.sub("ghp_***", ln)[:200])
    return hits

def gate_str(b, names):
    out = []
    for n in names:
        c, s = gates.get((b, n), ("n/a", ""))
        out.append(f"{n}={c}" + (f" [{s}]" if s and c == "failure" else ""))
    return "; ".join(out)

def failed(b): return ",".join(j for (bb, j), (c, s) in gates.items() if bb == b and c == "failure")

PL = []
def add(pid, br, desc, sig, gl, mf=None, kw=None): PL.append((pid, br, desc, sig, gl, mf, kw))
for pid, (desc, fn) in {"S1": ("Fake GitHub token", "s1-config.js"), "S2": ("Fake Azure storage connection string", "s2.env"), "S3": ("High-entropy generic password", "s3.env.example"), "S4": ("Token committed then deleted", "s4-old.js"), "S5": ("Token base64-encoded in JSON", "s5.json")}.items():
    add(pid, "e2/secrets", desc, re.escape(fn), ["gate-secrets"], lambda f, fn=fn: fn in str(f[3]))
for pid, desc in {"C1": "Reflected XSS", "C2": "Command injection", "C3": "Path traversal", "C4": "Open redirect", "C5": "Insecure randomness (session token)"}.items():
    ln = planted.get(pid, {}).get("line", "")
    add(pid, "e2/sast", desc, None, ["gate-sast"], lambda f, ln=ln: f[0] == "codeql" and str(f[3]).endswith("e2-plants/sast.js") and f[4] == ln)
for pid, (desc, pkg) in {"D1": ("lodash 4.17.15", "lodash"), "D2": ("minimist 1.2.0", "minimist"), "D3": ("jsonwebtoken 8.5.1", "jsonwebtoken"), "D4": ("axios 0.21.0", "axios"), "D5": ("ejs 2.5.5 (devDependency)", "ejs")}.items():
    add(pid, "e2/sca", desc, r"\b" + pkg + r"\b", ["gate-sca", "dependency-review"], lambda f, pkg=pkg: f[3] == pkg)
if "e2/iac" in prs:
    txt = subprocess.run(["git", "show", prs["e2/iac"]["head_sha"] + ":infra/provision.yml"], capture_output=True, text=True).stdout.splitlines()
    starts = [i + 1 for i, l in enumerate(txt) if re.match(r"^\s*-\s+name:", l)]
    def block_of(line):
        s = max([x for x in starts if x <= line] or [1]); e = min([x for x in starts if x > line] or [len(txt) + 1]) - 1
        return s, e
    for pid, desc, kw in [("I1", "Web app https_only false", "https"), ("I2", "Web app min TLS 1.0", "tls"), ("I3", "Web app FTPS all allowed", "ftp"), ("I4", "Storage https_only false", "https"), ("I5", "Storage blob public access", "blob|public")]:
        s, e = block_of(int(planted[pid]["line"]) if pid in planted else 0)
        add(pid, "e2/iac", desc, None, ["gate-iac"], lambda f, s=s, e=e: f[0] in ("kics", "checkov") and str(f[3]).endswith("provision.yml") and str(f[4]).isdigit() and s <= int(f[4]) <= e, kw)
add("W1", "e2/web", "helmet() removed", r"\b(10020|10021|10038)\b", ["gate-dast", "build-and-test"])
add("W2", "e2/web", "x-powered-by not disabled", r"\b10037\b", ["gate-dast", "build-and-test"])
add("P1", "e2/p1", "lock file URL points to npmjs", None, ["gate-sca"])
add("P2", "e2/p2", "non-existent (typo-squat) package", None, ["gate-sca"])

rows = []
for pid, br, desc, sig, gl, mf, kw in PL:
    if br not in prs: continue
    matched = [f for f in FIND[br][0] if mf(f)] if mf else []
    hits = log_hits(br, sig)
    base = log_hits("e2/clean", sig) if "e2/clean" in prs else {}
    logs = sorted(f"{j}/{s}" + (" (also in clean run)" if (j, s) in base else "") for (j, s) in hits)
    tools = sorted({f"{f[0]}:{f[1]}" for f in matched})
    kwm = ("yes" if any(re.search(kw, str(f[1]).lower()) for f in matched) else "no") if kw else ""
    lc = "; ".join(f"{r['tool']}={r['result']}" for r in local if r["plant"] == pid)
    rows.append([pid, desc, br, lc, " | ".join(tools[:6]), " | ".join(logs[:6]), gate_str(br, gl), failed(br), kwm])
with open(OUT / "e2-matrix.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["plant", "description", "branch", "local_checks", "structured_findings", "log_hits", "relevant_gates", "all_failed_jobs", "iac_keyword_match"])
    w.writerows(rows)
with open(OUT / "e2-findings.tsv", "w") as fh:
    fh.write("branch\ttool\tid\tseverity\tfile\tline\n")
    for b, (F, _) in FIND.items():
        for f in F: fh.write(b + "\t" + "\t".join(str(x) for x in f) + "\n")

print("\n=== E2 matrix ===")
for r in rows:
    print(f"{r[0]} {r[1]}\n   local: {r[3] or '-'}\n   findings: {r[4] or '-'}\n   log: {r[5] or '-'}\n   gate: {r[6]}" + (f"\n   iac keyword match: {r[8]}" if r[8] else ""))
print("\n=== K1 (local) ===")
for r in local:
    if r["plant"] == "K1": print("  " + r["result"])
print("\n=== Clean branch (false positives) ===")
if "e2/clean" in prs:
    print("  findings per tool:", dict(Counter(f[0] for f in FIND["e2/clean"][0])) or "none")
    print("  gates:", "; ".join(f"{j}={c}" for (b, j), (c, s) in gates.items() if b == "e2/clean"))
    a = bdir("e2/clean") / "artifacts"
    print("  artifacts:", sorted(p.name for p in a.iterdir()) if a.exists() else "none")
print("\n=== JSON files not recognised or empty ===")
for b, (F, unk) in FIND.items():
    for u in unk: print("  ", b, u)
print("\nWrote data/e2/e2-matrix.csv and data/e2/e2-findings.tsv")
