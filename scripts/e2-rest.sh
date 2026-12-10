#!/usr/bin/env bash
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
OUT=data/e2; RAW=data/e2-raw; BASE=$(cat data/e2/base-commit.txt)
rand() { python3 -c "import secrets,string,sys;print(''.join(secrets.choice(string.ascii_letters+string.digits) for _ in range(int(sys.argv[1]))))" "$1"; }
quiet_commit() { git commit -q --no-verify -m "$1"; }
local_commit() {  # plant message: records whether the pre-commit hook blocks the commit
  if git commit -q -m "$2" > "$RAW/precommit-$1.log" 2>&1; then
    echo "$1,pre-commit,passed" >> "$OUT/local.csv"
  else
    echo "$1,pre-commit,blocked" >> "$OUT/local.csv"; git commit -q --no-verify -m "$2"
  fi
}
pp() { echo "{\"security_and_analysis\":{\"secret_scanning_push_protection\":{\"status\":\"$1\"}}}" | gh api -X PATCH "repos/{owner}/{repo}" --input - >/dev/null && echo "  push protection: $1"; }
open_pr() {
  local url; url=$(gh pr create --base main --head "$1" --title "E2 planted flaws: $2 (do not merge)" --body "Experiment E2. Deliberately planted flaws. Close without merging.")
  echo "$1,${url##*/},$(git rev-parse "$1")" >> "$OUT/prs.csv"; echo "  PR #${url##*/} for $1"
}
push_open() { git push -q -u origin "$1" && open_pr "$1" "$2"; }
open_pr e2/secrets "secrets S1-S5"
echo "== sast (C1-C5)"
git switch -q -c e2/sast "$BASE"
mkdir -p app/e2-plants
cat > app/e2-plants/sast.js <<'JS'
const express = require('express');
const { exec } = require('child_process');
const fs = require('fs');
const path = require('path');
const router = express.Router();
router.get('/c1', (req, res) => { res.send('<p>' + req.query.q + '</p>'); });
router.get('/c2', (req, res) => { exec('ping -c 1 ' + req.query.host, (err, out) => res.send(String(out))); });
router.get('/c3', (req, res) => { fs.readFile(path.join(__dirname, req.query.file), (err, data) => res.send(data)); });
router.get('/c4', (req, res) => { res.redirect(req.query.next); });
router.get('/c5', (req, res) => { const sessionToken = Math.random().toString(36); res.cookie('sessionToken', sessionToken); res.send('ok'); });
module.exports = router;
JS
for i in 1 2 3 4 5; do echo "C$i,app/e2-plants/sast.js,$(grep -n "/c$i'" app/e2-plants/sast.js | cut -d: -f1)" >> "$OUT/planted-lines.csv"; done
git add app/e2-plants/sast.js; quiet_commit "E2 C1-C5: vulnerable code"
push_open e2/sast "SAST C1-C5"

echo "== sca (D1-D5)"
git switch -q -c e2/sca "$BASE"
bash scripts/npm-feed-auth.sh
( cd app
  npm install --package-lock-only --ignore-scripts --no-audit --no-fund lodash@4.17.15 minimist@1.2.0 jsonwebtoken@8.5.1 axios@0.21.0
  npm install --package-lock-only --ignore-scripts --no-audit --no-fund --save-dev ejs@2.5.5 )
if grep -q '"resolved": "https://registry.npmjs.org' app/package-lock.json; then echo "Lock file has npmjs URLs: the feed login did not work. Stop."; exit 1; fi
git add app/package.json app/package-lock.json; quiet_commit "E2 D1-D5: vulnerable dependencies"
push_open e2/sca "SCA D1-D5"

echo "== iac (I1-I5)"
git switch -q -c e2/iac "$BASE"
python3 scripts/e2_edit.py iac
git add infra/provision.yml; quiet_commit "E2 I1-I5: insecure IaC settings"
push_open e2/iac "IaC I1-I5"

echo "== web (W1-W2)"
git switch -q -c e2/web "$BASE"
python3 scripts/e2_edit.py web
git add app; quiet_commit "E2 W1-W2: security headers removed"
push_open e2/web "web headers W1-W2"

echo "== supply chain (P1)"
git switch -q -c e2/p1 "$BASE"
python3 scripts/e2_edit.py p1
git add app/package-lock.json; quiet_commit "E2 P1: lock file URL points to npmjs"
push_open e2/p1 "lock file source P1"

echo "== supply chain (P2)"
git switch -q -c e2/p2 "$BASE"
python3 scripts/e2_edit.py p2
git add app/package.json app/package-lock.json; quiet_commit "E2 P2: package missing from the feed"
push_open e2/p2 "typo-squat package P2"

echo "== clean control"
git switch -q -c e2/clean "$BASE"
mkdir -p e2-plants; echo "baseline: no planted flaw" > e2-plants/clean.txt
git add -f e2-plants/clean.txt; quiet_commit "E2 clean control"
push_open e2/clean "clean control"

git switch -q main
echo; echo "All branches and PRs created:"; cat "$OUT/prs.csv"
echo "Pipelines are running. Wait for my next message with the collection scripts."
