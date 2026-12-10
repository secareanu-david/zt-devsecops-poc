#!/usr/bin/env python3
"""E2 planted edits. Usage: python3 scripts/e2_edit.py iac|web|p1|p2"""
import base64, csv, glob, json, os, re, sys
from pathlib import Path

mode = sys.argv[1]
LINES = Path("data/e2/planted-lines.csv")

def note(pid, file, line):
    with LINES.open("a", newline="") as f:
        csv.writer(f).writerow([pid, file, line])

def sub(lines, pattern, repl, nth, pid, file):
    idx = [i for i, l in enumerate(lines) if re.match(pattern, l)]
    if len(idx) <= nth:
        sys.exit(f"FAIL {pid}: no line matches {pattern!r} (found {len(idx)}) in {file}")
    i = idx[nth]; old = lines[i]
    lines[i] = re.sub(pattern, repl, old)
    print(f"  {pid} line {i+1}: {old.strip()}  ->  {lines[i].strip()}")
    note(pid, file, i + 1)

if mode == "iac":
    p = "infra/provision.yml"
    L = Path(p).read_text().splitlines()
    sub(L, r'^(\s*)https_only:.*$', r'\1https_only: false', 0, "I1", p)
    sub(L, r'^(\s*)min_tls_version:.*$', r'\1min_tls_version: "1.0"', 0, "I2", p)
    sub(L, r'^(\s*)ftps_state:.*$', r'\1ftps_state: AllAllowed', 0, "I3", p)
    sub(L, r'^(\s*)https_only:.*$', r'\1https_only: false', 1, "I4", p)
    sub(L, r'^(\s*)allow_blob_public_access:.*$', r'\1allow_blob_public_access: true', 0, "I5", p)
    Path(p).write_text("\n".join(L) + "\n")

elif mode == "web":
    done = w2 = False
    for f in glob.glob("app/**/*.js", recursive=True):
        if "node_modules" in f:
            continue
        L = Path(f).read_text(errors="ignore").splitlines(); changed = False
        for i in reversed(range(len(L))):
            if re.match(r"^\s*app\.use\(\s*helmet\(.*\)\s*\)\s*;?\s*$", L[i]):
                print(f"  W1 {f}:{i+1}: removed {L[i].strip()}"); note("W1", f, i + 1)
                del L[i]; changed = done = True
            elif re.match(r"^\s*app\.disable\(\s*['\"]x-powered-by['\"]\s*\)\s*;?\s*$", L[i]):
                print(f"  W2 {f}:{i+1}: removed {L[i].strip()}"); note("W2", f, i + 1)
                del L[i]; changed = w2 = True
        if changed:
            Path(f).write_text("\n".join(L) + "\n")
    if not done:
        sys.exit("FAIL W1: no one-line app.use(helmet(...)) found under app/; send me the lines of the server file that mention helmet")
    if not w2:
        print("  W2: no app.disable('x-powered-by') line found; Express sends X-Powered-By once helmet is gone")
        note("W2", "(no explicit line)", "")

elif mode in ("p1", "p2"):
    lock_p = Path("app/package-lock.json")
    d = json.loads(lock_p.read_text())
    if "packages" not in d:
        sys.exit("FAIL: app/package-lock.json has no 'packages' section")
    pk = d["packages"]; pref = None
    for k, v in pk.items():
        m = re.match(r"^(https://pkgs\.dev\.azure\.com/.*?/npm/registry/)", v.get("resolved", "") if isinstance(v, dict) else "")
        if m:
            pref = m.group(1); break
    if not pref:
        sys.exit("FAIL: no feed URL found in app/package-lock.json")
    if mode == "p1":
        for k, v in pk.items():
            r = v.get("resolved", "") if isinstance(v, dict) else ""
            if k and r.startswith(pref):
                v["resolved"] = "https://registry.npmjs.org/" + r[len(pref):]
                print(f"  P1 {k}: {r}  ->  {v['resolved']}")
                note("P1", "app/package-lock.json", k); break
    else:
        name, ver = "lodahs", "1.0.0"
        url = f"{pref}{name}/-/{name}-{ver}.tgz"
        integ = "sha512-" + base64.b64encode(os.urandom(64)).decode()
        pk[""].setdefault("dependencies", {})[name] = ver
        pk["node_modules/" + name] = {"version": ver, "resolved": url, "integrity": integ}
        if isinstance(d.get("dependencies"), dict):
            d["dependencies"][name] = {"version": ver, "resolved": url, "integrity": integ}
        pkg = Path("app/package.json"); pj = json.loads(pkg.read_text())
        pj.setdefault("dependencies", {})[name] = ver
        pkg.write_text(json.dumps(pj, indent=2) + "\n")
        print(f"  P2 added {name}@{ver} -> {url}")
        note("P2", "app/package-lock.json", "node_modules/" + name)
    lock_p.write_text(json.dumps(d, indent=2) + "\n")
