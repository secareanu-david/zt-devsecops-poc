#!/usr/bin/env bash
# Rebuild every table and figure for E1-E5 from data/. Usage: scripts/reproduce-results.sh
set -uo pipefail
cd "$(dirname "$0")/.."
LOGS=$(mktemp -d); FAIL=0; mkdir -p results
need() { for f in "$@"; do [ -e "$f" ] || { echo "   missing input: $f"; return 1; }; done; }
step() {  # name, inputs (space separated), command...
  local name=$1 inputs=$2; shift 2
  printf '%-30s' "$name"
  if ! need $inputs >"$LOGS/need.txt" 2>&1; then echo "SKIPPED"; cat "$LOGS/need.txt"; FAIL=1; return; fi
  if "$@" >"$LOGS/out.txt" 2>&1; then echo "ok"; else echo "FAILED, last lines:"; tail -n 5 "$LOGS/out.txt"; FAIL=1; fi
}
step "E1 gate cost"            "data/e1-jobs.csv" python3 scripts/analyse_e1_gates.py
step "E1 labelled figure"      "data/e1-jobs.csv" python3 scripts/plot_e1.py
step "E2 detection matrix"     "data/e2/prs.csv data/e2/local.csv data/e2/gates.csv data/e2/planted-lines.csv" python3 scripts/e2_analyse.py
step "E3 time to remediation"  "data/e3/runs.csv data/e3/clock-offset.txt" python3 scripts/e3_analyse.py
step "E3 repeat (R1, n=10)"     "data/e3-n10/runs.csv" python3 scripts/e3_ci.py
step "E3-slow, E4, E5, index"  "data/e3-slow/injections.csv data/e4/runs.csv" python3 scripts/results_summary.py
echo; echo "== Tracked files that changed after the rebuild (empty = reproduced exactly; PNGs may differ in bytes)"
git status --short data scripts | grep -v '^??' || echo "none"
echo; [ "$FAIL" = 0 ] && echo "ALL STEPS OK" || echo "SOME STEPS FAILED OR SKIPPED"
exit "$FAIL"
