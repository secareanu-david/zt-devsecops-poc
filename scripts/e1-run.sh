#!/usr/bin/env bash
# E1 runner. Usage: scripts/e1-run.sh <schedule file> <runs csv>
# Dispatches ci-cd.yml once per schedule line (one gate level per line), one run at a time.
# Resumable: lines already in the runs csv are skipped. Clean stop: touch data/e1-stop
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
SCHEDULE="${1:?schedule file}"; LOG="${2:?runs csv}"; WF=ci-cd.yml
[ -f "$SCHEDULE" ] || { echo "Missing $SCHEDULE"; exit 1; }
[ -f "$LOG" ] || echo "seq,level,run_id,dispatched_at,conclusion,title" > "$LOG"
total=$(grep -c . "$SCHEDULE")

wait_idle() {
  local busy
  while true; do
    busy=$(gh run list --workflow "$WF" --limit 20 --json databaseId,status \
      -q '[.[] | select(.status != "completed") | "\(.databaseId):\(.status)"] | join(" ")')
    [ -z "$busy" ] && return 0
    echo "   waiting for unfinished ci-cd run(s): $busy"
    sleep 30
  done
}

n=0
while read -r lvl <&3; do
  [ -z "$lvl" ] && continue
  n=$((n+1))
  grep -q "^$n," "$LOG" && continue
  if [ -f data/e1-stop ]; then rm -f data/e1-stop; echo "Stop file found: stopped before line $n."; exit 0; fi
  wait_idle
  last=$(gh run list --workflow "$WF" --limit 1 --json databaseId -q '.[0].databaseId // 0')
  dispatched=$(date -u +%FT%TZ)
  gh workflow run "$WF" --ref main -f gate_level="$lvl" >/dev/null || { echo "Dispatch failed"; exit 1; }
  rid=""
  for _ in $(seq 1 36); do
    sleep 5
    cand=$(gh run list --workflow "$WF" --event workflow_dispatch --limit 1 --json databaseId -q '.[0].databaseId // 0')
    if [ "$cand" -gt "$last" ]; then rid=$cand; break; fi
  done
  [ -n "$rid" ] || { echo "Run for line $n did not appear within 3 minutes"; exit 1; }
  echo "[$n/$total] level $lvl -> run $rid (started $(date +%H:%M))"
  until [ "$(gh run view "$rid" --json status -q .status 2>/dev/null)" = "completed" ]; do sleep 20; done
  concl=$(gh run view "$rid" --json conclusion -q .conclusion)
  title=$(gh run view "$rid" --json displayTitle -q .displayTitle)
  echo "$n,$lvl,$rid,$dispatched,$concl,\"$title\"" >> "$LOG"
  echo "   $concl ($title)"
  sleep 30
done 3< "$SCHEDULE"
echo "Schedule complete: $(grep -c ',success,' "$LOG") successful runs in $LOG"
