#!/usr/bin/env bash
# Usage: scripts/e1-export.sh <runs csv> <output csv>
set -euo pipefail
IN="$1"; OUT="$2"
echo "seq,level,run_id,run_conclusion,head_sha,run_created,run_started,job,job_conclusion,job_started,job_completed" > "$OUT"
while IFS=, read -r n lvl rid _disp concl _rest <&3; do
  meta=$(gh api "repos/{owner}/{repo}/actions/runs/$rid" -q '[.head_sha,.created_at,.run_started_at] | @csv' | tr -d '"')
  gh api "repos/{owner}/{repo}/actions/runs/$rid/jobs?per_page=100" \
    -q '.jobs[] | [.name,.conclusion,.started_at,.completed_at] | @csv' | tr -d '"' |
  while read -r job; do echo "$n,$lvl,$rid,$concl,$meta,$job" >> "$OUT"; done
done 3< <(tail -n +2 "$IN")
echo "Wrote $(( $(wc -l < "$OUT") - 1 )) job rows to $OUT"
