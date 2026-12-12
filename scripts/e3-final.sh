#!/usr/bin/env bash
# Final collection for the E3 slow-detector test, plus the E5 baseline snapshot.
set -uo pipefail
: "${SUFFIX:?export SUFFIX first}"
OUT=data/e3-slow
TP=$(cat "$OUT/paused-at.txt"); T1=$(awk -F, '$1=="R1"{print $2}' "$OUT/injections.csv"); T4=$(awk -F, '$1=="R4"{print $2}' "$OUT/injections.csv")
secs() { echo $(( $(date -u -d "$2" +%s) - $(date -u -d "$1" +%s) )); }
san() { sed -E 's#/subscriptions/[0-9a-fA-F-]{36}#/subscriptions/<id>#g'; }
echo "injected R1 $T1, R4 $T4; event path paused from $TP; now $(date -u +%FT%TZ)"

echo; echo "== A1. watcher: changes in the log"
awk -F, 'NR==1 || $2!=a || $3!=b || $4!=c || $5!=d {print} {a=$2;b=$3;c=$4;d=$5}' "$OUT/watch.csv"
cat "$OUT/watch-done.txt" 2>/dev/null || echo "watcher still running or cut off; last row: $(tail -n 1 "$OUT/watch.csv")"

echo; echo "== A2. drift present right now?"
echo "web https_only: $(az webapp show -g rg-zt-app -n "app-zt-$SUFFIX" --query httpsOnly -o tsv --only-show-errors)   storage public blob: $(az storage account show -g rg-zt-app -n "stzt$SUFFIX" --query allowBlobPublicAccess -o tsv --only-show-errors)"

echo; echo "== A3. scheduled safety-net runs after the injection"
gh run list --workflow remediate.yml --event schedule --limit 6 --json databaseId,createdAt -q '.[]|[.databaseId,.createdAt]|@tsv' | sort -k2 > "$OUT/schedule-runs.tsv"
FOUND=0
while IFS=$'\t' read -r id created; do
  [[ "$created" > "$T1" ]] || continue
  d="$OUT/raw-$id"; gh run download "$id" -n remediation-evidence -D "$d" >/dev/null 2>&1 || { echo "run $id ($created): no artifact"; continue; }
  f=$(find "$d" -name timings.json | head -1); [ -n "$f" ] || continue
  tasks=$(jq -r '.drift_tasks' "$f"); rem=$(jq -r '.remediated' "$f")
  echo "run $id created $created: drift_tasks=$tasks remediated=$rem"
  if [ "$tasks" -ge 1 ] 2>/dev/null && [ -n "$rem" ]; then FOUND=1
    echo "SAFETY NET FIXED IT: $(secs "$T1" "$rem") s after the R1 injection ($(( $(secs "$T1" "$rem") / 60 )) min)"; break; fi
done < "$OUT/schedule-runs.tsv"
[ "$FOUND" = 1 ] || echo "no scheduled run has fixed the drift yet (runs seen: $(wc -l < "$OUT/schedule-runs.tsv"))"

echo; echo "== A4. Azure Policy: first NonCompliant and first Compliant after, per assignment"
az policy state list -g rg-zt-app --all --from "$TP" --only-show-errors \
  --query "[?policyAssignmentName=='zt-app-https' || policyAssignmentName=='zt-st-public'].{t:timestamp,a:policyAssignmentName,s:complianceState}" -o tsv | sort > "$OUT/policy-history.tsv"
awk -F'\t' '$3=="NonCompliant" && !n[$2]++ {print "first NonCompliant:", $1, $2} $3=="Compliant" && n[$2] && !c[$2]++ {print "Compliant again:   ", $1, $2}' "$OUT/policy-history.tsv"

echo; echo "== A5. Defender recommendations exported to Log Analytics"
az extension add -n log-analytics -y --only-show-errors >/dev/null 2>&1 || true
WS=$(az monitor log-analytics workspace show -g rg-zt-ops -n law-zt-ops --query customerId -o tsv --only-show-errors)
az monitor log-analytics query -w "$WS" --only-show-errors -o tsv --analytics-query \
 "SecurityRecommendation | where TimeGenerated > datetime($TP) | where AssessedResourceId contains 'rg-zt-app' | where RecommendationDisplayName has_any ('HTTPS','public access') | project TimeGenerated, RecommendationState, RecommendationDisplayName | order by TimeGenerated asc | take 20" 2>&1 | san | tee "$OUT/defender-export.tsv"
[ -s "$OUT/defender-export.tsv" ] || echo "(no rows: Defender exported no change for these recommendations)"
az monitor log-analytics query -w "$WS" --only-show-errors -o tsv --analytics-query "SecurityRecommendation | summarize rows=count(), latest=max(TimeGenerated)" 2>&1 | head -2

echo; echo "== A6. control: every write to the web app and storage since the injection (time, caller, operation, short correlation id)"
az monitor activity-log list -g rg-zt-app --max-events 1000 --start-time "$T1" --only-show-errors \
  --query "[?status.value=='Succeeded' && contains(operationName.value,'write') && (contains(operationName.value,'Microsoft.Web/sites') || contains(operationName.value,'Microsoft.Storage/storageAccounts'))].{t:eventTimestamp,c:caller,o:operationName.value,corr:correlationId}" -o tsv \
  | sed -E 's/59bc92ff-[0-9a-f-]+/id-gh-deploy/; s/6cb36de0-[0-9a-f-]+/id-gh-remediate/; s/\t([0-9a-f]{8})-[0-9a-f-]{27}$/\t\1/' | sort | tee "$OUT/writes.tsv"

echo; echo "== B. E5: baseline snapshot (rg-zt-baseline) and the clean rg-zt-app snapshot taken at the start"
scripts/e5-snapshot.sh rg-zt-baseline >/dev/null
BASE=$(ls -t data/e5/rg-zt-baseline-*.txt | head -1); APPS=$(ls data/e5/rg-zt-app-*.txt | head -1)
echo "--- baseline ($BASE)"; sed -n '1,40p' "$BASE"
echo "--- clean rg-zt-app ($APPS)"; sed -n '1,40p' "$APPS"
