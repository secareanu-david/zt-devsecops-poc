#!/usr/bin/env bash
# E1 gate-cost runner. Usage: scripts/e1-fast.sh <schedule file> <runs csv>
# One gate level per schedule line, PAR runs at a time (default 3).
# Each run is cancelled as soon as build-and-test starts: gates are done, deploy never starts.
# Resumable: lines already in the runs csv are skipped. Clean stop: touch data/e1-stop
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
SCHEDULE="${1:?schedule file}"; LOG="${2:?runs csv}"; WF=ci-cd.yml; PAR="${PAR:-3}"
[ -f "$SCHEDULE" ] || { echo "Missing $SCHEDULE"; exit 1; }
[ -f "$LOG" ] || echo "seq,level,run_id,dispatched_at,outcome,title" > "$LOG"
total=$(grep -c . "$SCHEDULE")

# cancel leftovers of an interrupted session
for s in queued in_progress waiting; do
  gh run list --workflow "$WF" --status "$s" --json databaseId -q '.[].databaseId' |
  while read -r id; do gh run cancel "$id" >/dev/null 2>&1 < /dev/null; done
done

measure() {
  local n="$1" lvl="$2" rid="$3" disp="$4" outcome="" bs pending njobs
  for _ in $(seq 1 200); do
    read -r bs pending njobs < <(gh api "repos/{owner}/{repo}/actions/runs/$rid/jobs?per_page=100" \
      -q '[([.jobs[]|select(.name=="build-and-test")|.status][0] // "none"), ([.jobs[]|select(.status!="completed")]|length), (.jobs|length)] | @tsv' 2>/dev/null) || { sleep 7; continue; }
    if [ "$bs" = in_progress ] || [ "$bs" = completed ]; then
      gh run cancel "$rid" >/dev/null 2>&1; outcome=cancelled; break
    fi
    if [ "${njobs:-0}" -gt 0 ] && [ "${pending:-1}" -eq 0 ]; then outcome=ended_without_build; break; fi
    sleep 7
  done
  [ -n "$outcome" ] || { gh run cancel "$rid" >/dev/null 2>&1; outcome=timeout; }
  echo "$n,$lvl,$rid,$disp,$outcome,\"E1 gate cost\"" >> "$LOG"
  echo "[$n/$total] L$lvl run $rid -> $outcome"
}

n=0
while read -r lvl <&3; do
  [ -z "$lvl" ] && continue
  n=$((n+1))
  grep -q "^$n," "$LOG" && continue
  if [ -f data/e1-stop ]; then rm -f data/e1-stop; echo "Stop file found: stopping before line $n."; break; fi
  while [ "$(jobs -rp | wc -l)" -ge "$PAR" ]; do sleep 3; done
  last=$(gh run list --workflow "$WF" --event workflow_dispatch --limit 1 --json databaseId -q '.[0].databaseId // 0')
  disp=$(date -u +%FT%TZ)
  gh workflow run "$WF" --ref main -f gate_level="$lvl" >/dev/null || { echo "Dispatch failed"; break; }
  rid=""
  for _ in $(seq 1 60); do
    sleep 3
    cand=$(gh run list --workflow "$WF" --event workflow_dispatch --limit 1 --json databaseId -q '.[0].databaseId // 0')
    if [ "$cand" -gt "$last" ]; then rid=$cand; break; fi
  done
  [ -n "$rid" ] || { echo "Run for line $n did not appear within 3 minutes"; break; }
  measure "$n" "$lvl" "$rid" "$disp" < /dev/null &
  sleep 2
done 3< "$SCHEDULE"
wait
echo "Finished: $(grep -c ',cancelled,' "$LOG") valid-looking runs of $total schedule lines in $LOG"
