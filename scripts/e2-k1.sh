#!/usr/bin/env bash
# E2 K1: the pipeline's pinned Trivy, same flags as the image gate, on an outdated Node base image.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
TRIVY=aquasec/trivy@sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb
IMG=node:18.12.0-alpine
mkdir -p data/e2-raw
docker run --rm "$TRIVY" image --quiet --ignore-unfixed --severity HIGH,CRITICAL --format json "$IMG" > data/e2-raw/k1-trivy.json 2> data/e2-raw/k1-trivy.err
N=$(python3 -c "import json;d=json.load(open('data/e2-raw/k1-trivy.json'));print(sum(len(r.get('Vulnerabilities') or []) for r in d.get('Results') or []))" 2>/dev/null || echo error)
echo "K1,trivy-image-local,$N fixable HIGH/CRITICAL findings in $IMG" >> data/e2/local.csv
echo "K1: $N fixable HIGH/CRITICAL findings in $IMG"
