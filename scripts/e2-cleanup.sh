#!/usr/bin/env bash
# E2 cleanup: close PRs, delete branches, resolve fake-secret alerts, make sure push protection is on.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
git switch -q main
echo '{"security_and_analysis":{"secret_scanning_push_protection":{"status":"enabled"}}}' | gh api -X PATCH "repos/{owner}/{repo}" --input - >/dev/null && echo "push protection: enabled"
tail -n +2 data/e2/prs.csv | while IFS=, read -r br pr sha; do
  gh pr close "$pr" --delete-branch --comment "E2 finished" >/dev/null 2>&1 && echo "closed PR #$pr and deleted $br"
  git branch -D "$br" >/dev/null 2>&1
done
SINCE=$(date -u -r data/e2/base-commit.txt +%FT%TZ)
gh api "repos/{owner}/{repo}/secret-scanning/alerts?state=open&per_page=100" --paginate -q ".[] | select(.created_at > \"$SINCE\") | .number" | while read -r n; do
  gh api -X PATCH "repos/{owner}/{repo}/secret-scanning/alerts/$n" -f state=resolved -f resolution=used_in_tests >/dev/null && echo "resolved secret alert #$n (used in tests)"
done
echo "Cleanup done"
