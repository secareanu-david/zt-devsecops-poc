#!/usr/bin/env bash
# E3 slow detector: pause the event path, inject R1 and R4, restore the event path. The drift stays until the 6-hour safety-net run.
set -euo pipefail
: "${SUFFIX:?export SUFFIX first}"
OUT=data/e3-slow; mkdir -p "$OUT"
TOPIC=egst-zt-app; SUB=drift-to-function
G=$(az eventgrid system-topic list --query "[?name=='$TOPIC'].resourceGroup | [0]" -o tsv)
[ -n "$G" ] || { echo "system topic $TOPIC not found"; exit 1; }
getvals() { az eventgrid system-topic event-subscription show -g "$G" --system-topic-name "$TOPIC" -n "$SUB" \
  --query "filter.advancedFilters[?key=='data.operationName'].values | [0]" -o tsv | sort; }
mapfile -t VALS < <(getvals)
[ "${#VALS[@]}" -ge 3 ] || { echo "could not read the current filter"; exit 1; }
printf '%s\n' "${VALS[@]}" > "$OUT/filter-backup.txt"
echo "current filter ($G): ${VALS[*]}"
ACTIVE=$(for s in in_progress queued pending; do gh run list --workflow remediate.yml --status $s --json databaseId -q length; done | paste -sd+ | bc)
[ "$ACTIVE" = "0" ] || { echo "a remediation run is still active, try again later"; exit 1; }

PAUSED=0
restore() {
  if [ "$PAUSED" = "1" ]; then
    echo "== restoring the event filter"
    az eventgrid system-topic event-subscription update -g "$G" --system-topic-name "$TOPIC" -n "$SUB" \
      --advanced-filter data.operationName StringIn "${VALS[@]}" -o none
    PAUSED=0
    mapfile -t NOW < <(getvals)
    if [ "$(printf '%s\n' "${NOW[@]}")" = "$(cat "$OUT/filter-backup.txt")" ]; then echo "filter restored: ${NOW[*]}"; else echo "WARNING: filter differs from backup, check $OUT/filter-backup.txt"; fi
  fi
}
trap restore EXIT

TP=$(date -u +%FT%TZ); echo "$TP" > "$OUT/paused-at.txt"
echo "== pausing the event path at $TP"
az eventgrid system-topic event-subscription update -g "$G" --system-topic-name "$TOPIC" -n "$SUB" \
  --advanced-filter data.operationName StringIn Microsoft.Web/sites/write-paused -o none
PAUSED=1
getvals
echo "waiting 90 s for the change to propagate"; sleep 90

echo "scenario,t0_utc,result" > "$OUT/injections.csv"
inject() { local s="$1"; shift; local t0; t0=$(date -u +%FT%TZ)
  if "$@" --output none; then echo "$s,$t0,applied" >> "$OUT/injections.csv"; else echo "$s,$t0,refused" >> "$OUT/injections.csv"; fi
  echo "$s injected at $t0"; }
inject R1 az webapp update -g rg-zt-app -n "app-zt-$SUFFIX" --https-only false
inject R4 az storage account update -g rg-zt-app -n "stzt$SUFFIX" --allow-blob-public-access true

echo "keeping the event path paused for ${PAUSE_AFTER:-1500} s (Azure re-sends each write event about 10 minutes later)"; sleep "${PAUSE_AFTER:-1500}"
restore
echo "remediation runs created since the pause (expect 0):"
gh run list --workflow remediate.yml --event repository_dispatch --limit 5 --json createdAt -q "[.[] | select(.createdAt > \"$TP\")] | length"
H=$(date -u +%H); for n in 0 6 12 18; do if [ "$H" -lt "$n" ]; then NEXT=$n; break; fi; done
echo "next scheduled safety-net run: about $(printf '%02d' "${NEXT:-24}"):17 UTC (cron 17 */6)"
cat "$OUT/injections.csv"
