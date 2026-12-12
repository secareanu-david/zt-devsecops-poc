# zt-devsecops-poc

[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/secareanu-david/zt-devsecops-poc/badge)](https://scorecard.dev/viewer/?uri=github.com/secareanu-david/zt-devsecops-poc)

Proof of concept for the Master's dissertation **"Zero Trust Governance in Azure: Evaluating the Impact of DevSecOps Security Gates and Event-Driven CSPM Remediation on Deployment Velocity and Security Posture"**.

It is an end-to-end DevSecOps pipeline on Azure (GitHub Actions), built only with free tools and an Azure for Students credit. It does two things:

1. **Prevents** bad changes before deployment, using security gates in the pipeline and Azure Policy in Deny mode.
2. **Repairs** drift after deployment, using an event-driven loop: Azure Event Grid, an Azure Function, GitHub `repository_dispatch`, then Ansible check, apply and verify.

The cost of the gates is shown only by **measured time per step**, so the reader can judge the impact from the numbers. No user study was run.

## Architecture in short

| Part | What it is | Where |
|---|---|---|
| Identity | GitHub OIDC federation to user-assigned managed identities (no stored cloud secrets) | `infra/` |
| Pipeline | Gates: secrets (Betterleaks), SAST (CodeQL), SCA (npm audit, Trivy), IaC (KICS, Checkov report only), tests, DAST (ZAP baseline), dependency review. Deploy only from `main` through the `production` environment | `.github/workflows/ci-cd.yml` |
| Supply chain | SHA-pinned actions, provenance and SBOM attestations, Azure Artifacts feed, GHCR image pinned by digest | workflows, `Dockerfile` |
| Governance | Azure Policy (Audit or Deny) and Defender for Cloud Foundational CSPM exported to Log Analytics | `governance/assign-policies.sh` |
| Remediation | Event Grid, Function, `repository_dispatch`, Ansible check/apply/verify | `.github/workflows/remediate.yml`, `remediation/` |
| Repo hygiene | Branch ruleset with seven required checks, OpenSSF Scorecard | `.github/workflows/scorecard.yml` |

Region: Sweden Central (Container Apps in Switzerland North). Ansible is used instead of Terraform.

## Repository layout

| Folder or file | Content |
|---|---|
| `app/` | sample application that is deployed |
| `infra/` | Ansible playbook and variables that create the Azure resources |
| `governance/` | `assign-policies.sh` (Audit or Deny) |
| `remediation/` | Ansible remediation playbook used by `remediate.yml` |
| `experiments/` | files used to run the experiments |
| `scripts/` | experiment runners, analysis scripts, `reproduce-results.sh` |
| `data/` | raw measurements of every experiment (E1 to E5) |
| `results/` | summaries rebuilt from `data/` (start with `results/INDEX.md`) |
| `lab-notes.md` | working notes |

## Experiments

| ID | Question | Data | Rebuilt summary |
|---|---|---|---|
| E1 | How much time does each gate add? (`gate_level` 0 to 5) | `data/e1-*` | `results/` (see INDEX) |
| E2 | Which tool catches which planted flaw? | `data/e2`, `data/e2-raw` | `results/` |
| E3 | How fast is drift detected and fixed, by which detector? | `data/e3`, `data/e3-n10`, `data/e3-slow` | `results/e3-*.csv` |
| E4 | Does prevention (Deny) beat remediation (Audit)? | `data/e4` | `results/e4-*.csv` |
| E5 | How much better is the posture of the hardened resource group? | `data/e5` | `results/e5-summary.csv` |

Main findings (full numbers and confidence intervals are in `results/INDEX.md`):

- Event-driven remediation fixed drift in a median of about 3 minutes (R1 repeated 10 times: median 189 s, range 166 to 217 s, from the Azure event time to verified fix).
- The slow detectors are far behind: Azure Policy flagged the drift after about 15 to 19 minutes, Defender CSPM after about 4 h 52 min, and the scheduled safety net fixed it after about 11 h 4 min (one run each).
- Azure Policy in Deny mode refused three of five injectable drift types at write time; the other two were fixed by the loop in about 3 minutes.
- The default-configured baseline had 7 healthy and 6 unhealthy Defender assessments; the hardened group had 12 healthy and 1 unhealthy.

## Reproduce the results (no Azure account needed)

All figures are rebuilt from the committed raw data in `data/`.

```bash
git clone https://github.com/secareanu-david/zt-devsecops-poc.git
cd zt-devsecops-poc
python3 -m venv .venv && source .venv/bin/activate
pip install -r scripts/requirements-analysis.txt
./scripts/reproduce-results.sh
```

The script runs the E1 to E5 analysis scripts in order, rewrites the files in `results/`, and prints `ALL STEPS OK` when every step worked. It also lists tracked files that changed after the rebuild; `none` means your result is identical to the committed one. Then open `results/INDEX.md`.

Notes:

- Timings use the Azure `event_time` of each write, not the local clock (the lab computer clock drifted up to about 8 s against GitHub).
- Raw logs are not committed; the committed `timings.json` files and CSVs are enough to rebuild every table.
- Email addresses in committed data were replaced with `<user>`.

## Re-run the experiments (needs an Azure subscription)

Everything here runs on the Azure for Students credit. Check the cost before you start and delete the resource groups when you finish.

1. Create the identities and resources with Ansible (`infra/`): install it with `scripts/install-ansible.sh`, then `cd infra && ansible-galaxy collection install -r requirements.yml && ansible-playbook provision.yml`.
2. Set the repository secrets, variables and the `production` and `remediation` environments, and the ruleset that requires the seven checks.
3. Assign the policies: `governance/assign-policies.sh Audit` (or `Deny`).
4. Run the experiments from `scripts/`. Each runner writes to `data/<name>`; set `E_OUT` to write somewhere else, for example `E_OUT=data/e3-n10 python3 scripts/e3_run.py --n 10 --scen R1`.
5. Run `./scripts/reproduce-results.sh` again to rebuild `results/`.

Clean up when done:

```bash
az group delete -n rg-zt-app --yes --no-wait
az group delete -n rg-zt-ops --yes --no-wait
```

## Limits to know about

- Small samples: E3 has 3 runs per scenario (10 for R1); the slow detectors and E4 have one run each.
- One tenant, one subscription, one small application; Defender Secure Score is subscription-wide.
- TLS and FTPS policies can only be Audit, and the Container Apps HTTPS policy is not available in this tenant.
- The dispatch token is a fine-grained PAT that expires on 22 February 2027.

## Licence

See `LICENSE`.
