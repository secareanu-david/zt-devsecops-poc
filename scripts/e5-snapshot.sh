#!/usr/bin/env bash
# usage: scripts/e5-snapshot.sh <resource-group>   (writes data/e5/<rg>-<utc>.txt)
set -uo pipefail
RG="${1:?usage: e5-snapshot.sh <resource-group>}"
mkdir -p data/e5
OUTF="data/e5/${RG}-$(date -u +%Y%m%dT%H%M%SZ).txt"
{
  echo "== Snapshot of $RG at $(date -u +%FT%TZ)"
  echo "== Secure Score (subscription-wide, the same for every resource group)"
  az security secure-scores list --only-show-errors \
    --query "[].{score:displayName, current:score.current, max:score.max, percent:score.percentage}" -o table
  echo "== Policy compliance summary for $RG"
  az policy state summarize -g "$RG" --only-show-errors \
    --query "results.{nonCompliantResources:nonCompliantResources, nonCompliantPolicies:nonCompliantPolicies}" -o json
  echo "== Non-compliant resource and assignment"
  az policy state list -g "$RG" --only-show-errors --filter "complianceState eq 'NonCompliant'" \
    --query "[].{resource:resourceId, assignment:policyAssignmentName}" -o tsv | sed -E 's#/subscriptions/[0-9a-fA-F-]{36}#/subscriptions/<id>#' | sort
  echo "== Defender assessments for $RG (status, name)"
  az security assessment list --only-show-errors -o json | jq -r --arg rg "/resourcegroups/$RG/" '
    .[] | select(.id | ascii_downcase | contains($rg)) | [.status.code, .displayName] | @tsv' | sort
} 2>&1 | tee "$OUTF"
echo "saved: $OUTF"
