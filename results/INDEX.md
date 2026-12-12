# Results index

Every number in chapters 6 and 7 comes from one of the output files below. Rebuild them with `scripts/reproduce-results.sh`.

## E1 gate cost and velocity
- Script: `scripts/analyse_e1_gates.py, scripts/plot_e1.py`
- Raw inputs: `yes data/e1-jobs.csv`, `yes data/e1-runs.csv`
- Outputs: `yes data/e1-summary.csv`, `yes data/e1-parallel.csv`, `yes data/e1-gate-cost.png`, `yes data/e1-gate-cost-labelled.png`

## E2 detection matrix
- Script: `scripts/e2_analyse.py`
- Raw inputs: `yes data/e2/prs.csv`, `yes data/e2/local.csv`, `yes data/e2/gates.csv`, `yes data/e2/planted-lines.csv`
- Outputs: `yes data/e2/e2-matrix.csv`, `yes data/e2/e2-findings.tsv`

## E3 time to remediation
- Script: `scripts/e3_analyse.py`
- Raw inputs: `yes data/e3/runs.csv`, `yes data/e3/clock-offset.txt`
- Outputs: `yes data/e3/e3-summary.csv`, `yes data/e3/e3-time-to-remediation.png`

## E3 slow detectors
- Script: `scripts/results_summary.py`
- Raw inputs: `yes data/e3-slow/injections.csv`, `yes data/e3-slow/policy-history.tsv`, `yes data/e3-slow/defender-export.tsv`, `yes data/e3-slow/writes.tsv`
- Outputs: `yes results/e3-slow-summary.csv`

## E4 prevention (Deny)
- Script: `scripts/results_summary.py`
- Raw inputs: `yes data/e4/runs.csv`, `yes data/e4/refusals-sanitized.txt`, `yes data/e4-deny-assigned.txt`
- Outputs: `yes results/e4-summary.csv`

## E5 baseline vs hardened
- Script: `scripts/results_summary.py`
- Raw inputs: `yes data/e5/baseline-created.txt`
- Outputs: `yes results/e5-summary.csv`
