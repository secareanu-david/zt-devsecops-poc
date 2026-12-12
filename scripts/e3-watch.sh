#!/usr/bin/env bash
# Read-only watcher: every 2 minutes records the real state of R1/R4 and what Policy and Defender say. Stops after the drift was seen and fixed.
set -uo pipefail
: "${SUFFIX:?export SUFFIX first}"
OUT=data/e3-slow; mkdir -p "$OUT"; F="$OUT/watch.csv"
echo "utc,web_https_only,storage_public_blob,policy_noncompliant,defender_https_and_public" > "$F"
SEEN=0; OKN=0; END=$(( $(date +%s) + 12*3600 ))
while [ "$(date +%s)" -lt "$END" ] && [ ! -e "$OUT/stop-watch" ]; do
  T=$(date -u +%FT%TZ)
  W=$(az webapp show -g rg-zt-app -n "app-zt-$SUFFIX" --query httpsOnly -o tsv --only-show-errors 2>/dev/null)
  S=$(az storage account show -g rg-zt-app -n "stzt$SUFFIX" --query allowBlobPublicAccess -o tsv --only-show-errors 2>/dev/null)
  P=$(az policy state list -g rg-zt-app --filter "complianceState eq 'NonCompliant'" --only-show-errors \
        --query "length([?policyAssignmentName=='zt-app-https' || policyAssignmentName=='zt-st-public'])" -o tsv 2>/dev/null)
  D=$(az security assessment list --only-show-errors -o json 2>/dev/null | jq -r '[.[]|select(.id|ascii_downcase|contains("/resourcegroups/rg-zt-app/"))|select(.displayName=="Web Application should only be accessible over HTTPS" or .displayName=="Storage account public access should be disallowed")|.status.code]|join("/")')
  echo "$T,$W,$S,$P,$D" >> "$F"
  if [ "$W" = "false" ] || [ "$S" = "true" ]; then SEEN=1; OKN=0
  elif [ "$SEEN" = "1" ] && [ "$W" = "true" ] && [ "$S" = "false" ]; then OKN=$((OKN+1)); [ "$OKN" -ge 3 ] && break
  fi
  sleep 120
done
echo "watcher finished at $(date -u +%FT%TZ)" >> "$OUT/watch-done.txt"
