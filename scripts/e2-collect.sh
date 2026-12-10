#!/usr/bin/env bash
# E2: wait for the PR pipeline runs, collect results, build the matrix.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
OUT=data/e2; RAW=data/e2-raw
[ -f "$OUT/prs.csv" ] || { echo "Run scripts/e2-plant.sh first"; exit 1; }
run_for() { gh run list --workflow ci-cd.yml --branch "$1" --event pull_request --limit 20 --json databaseId,headSha,status,conclusion -q "[.[] | select(.headSha==\"$2\")][0] | \"\(.databaseId) \(.status) \(.conclusion)\""; }
for _ in $(seq 1 240); do
  pending=0
  while IFS=, read -r br pr sha; do
    read -r rid st cc <<< "$(run_for "$br" "$sha")"
    if [ "$st" != completed ]; then pending=$((pending+1)); continue; fi
    if [ "$cc" = cancelled ] && [ ! -f "$RAW/.rerun-$rid" ]; then touch "$RAW/.rerun-$rid"; gh run rerun "$rid" >/dev/null 2>&1; pending=$((pending+1)); fi
  done < <(tail -n +2 "$OUT/prs.csv")
  [ "$pending" -eq 0 ] && break
  echo "$(date +%H:%M:%S) waiting for $pending run(s)"; sleep 15
done
echo "branch,job,conclusion,failed_step" > "$OUT/gates.csv"
while IFS=, read -r br pr sha; do
  d="$RAW/${br//\//_}"; mkdir -p "$d"
  read -r rid st cc <<< "$(run_for "$br" "$sha")"
  echo "$br: run $rid ($cc)"
  gh api "repos/{owner}/{repo}/actions/runs/$rid/jobs?per_page=100" -q '.jobs[] | [.name, .conclusion, ((.steps // []) | map(select(.conclusion=="failure") | .name) | join(";"))] | @csv' | awk -v b="$br" '{print b","$0}' >> "$OUT/gates.csv"
  gh run view "$rid" --log > "$d/run.log" 2>/dev/null || true
  gh run download "$rid" -D "$d/artifacts" >/dev/null 2>&1 || echo "  (no artifacts)"
  gh api "repos/{owner}/{repo}/code-scanning/alerts?ref=refs/pull/$pr/merge&per_page=100" --paginate -q '.[] | [.rule.id, (.rule.security_severity_level // .rule.severity), .most_recent_instance.location.path, .most_recent_instance.location.start_line] | @tsv' > "$d/codeql-alerts.tsv" 2>/dev/null || true
done < <(tail -n +2 "$OUT/prs.csv")
bash scripts/e2-k1.sh
python3 scripts/e2_analyse.py
grep -rl 'ghp_' "$OUT" 2>/dev/null && echo "WARNING: a token-like string is in $OUT; do not commit it"
