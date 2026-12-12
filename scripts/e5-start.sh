#!/usr/bin/env bash
# E5 start: create the unhardened baseline group, assign the same policies (Audit), take the "after" snapshot of rg-zt-app, record the Scorecard.
set -euo pipefail
: "${REGION:?export REGION first}"; : "${SUFFIX:?export SUFFIX first}"
RG=rg-zt-baseline; PLAN="asp-zt-base-$SUFFIX"; APP="app-zt-base-$SUFFIX"; ST="stztbase$SUFFIX"
mkdir -p data/e5
date -u +%FT%TZ > data/e5/baseline-created.txt

echo "== creating $RG in $REGION with default settings"
az group create -n "$RG" -l "$REGION" --only-show-errors -o none
az appservice plan create -g "$RG" -n "$PLAN" --is-linux --sku F1 -l "$REGION" --only-show-errors -o none
az webapp create -g "$RG" -p "$PLAN" -n "$APP" --runtime "NODE:24-lts" --only-show-errors -o none \
  || az webapp create -g "$RG" -p "$PLAN" -n "$APP" --runtime "NODE:22-lts" --only-show-errors -o none
az storage account create -g "$RG" -n "$ST" -l "$REGION" --sku Standard_LRS --only-show-errors -o none

{
  echo "== Baseline settings (all defaults) $(date -u +%FT%TZ)"
  az webapp show -g "$RG" -n "$APP" --query "{httpsOnly:httpsOnly}" -o json
  az webapp config show -g "$RG" -n "$APP" --query "{minTlsVersion:minTlsVersion, ftpsState:ftpsState, http20Enabled:http20Enabled}" -o json
  az storage account show -g "$RG" -n "$ST" --query "{httpsOnly:enableHttpsTrafficOnly, publicBlobAccess:allowBlobPublicAccess, minTls:minimumTlsVersion, sharedKey:allowSharedKeyAccess, networkDefault:networkRuleSet.defaultAction}" -o json
} | tee data/e5/baseline-settings.txt

echo "== assigning the same policies in Audit mode"
TARGET_RG="$RG" ./governance/assign-policies.sh Audit
az policy state trigger-scan -g "$RG" --no-wait --only-show-errors || true

echo "== snapshot of rg-zt-app (clean state)"
scripts/e5-snapshot.sh rg-zt-app >/dev/null
echo "== OpenSSF Scorecard (first recording)"
curl -fsS "https://api.securityscorecards.dev/projects/github.com/secareanu-david/zt-devsecops-poc" \
  | jq '{date, score, checks: [.checks[] | {name, score}]}' | tee "data/e5/scorecard-$(date -u +%Y%m%d).json" | jq -c '{date, score}' \
  || echo "Scorecard API has no result yet; open https://scorecard.dev/viewer/?uri=github.com/secareanu-david/zt-devsecops-poc instead"
echo "== done. Baseline created at $(cat data/e5/baseline-created.txt). Snapshot the baseline in about 24 hours."
