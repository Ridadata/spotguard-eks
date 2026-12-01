---
name: preflight
description: Run every local quality check of this repository (shell syntax + shellcheck, Python syntax + unit tests, YAML, kubeconform, terraform fmt, secret scan) WITHOUT touching AWS, then fix what fails. Use before committing, before opening a pull request, or when asked to verify the project.
---

# Preflight: local checks, no AWS

1. Run `./scripts/local-checks.sh` (same as `make check`; on Windows Git Bash call the script directly).
2. For each `FAIL`, show the exact failing output, fix the **cause** and run the script again. Never weaken,
   skip or delete a check.
   - `unit tests` failing on the dashboard: run `make dashboard` (or `python monitoring/gen_dashboard.py monitoring/dashboard-spot.json`).
   - `terraform fmt`: run `terraform -chdir=terraform fmt -recursive`.
   - Python tests: `python -B -m unittest discover -s tests -v` shows details.
3. `SKIP` lines mean a tool is missing locally. Say which ones; CI (`.github/workflows/ci.yaml`) runs them all.
4. Finish with a short PASS / SKIP / FAIL summary.

Never run an AWS command, `terraform init/plan/apply` or anything in `scripts/NN-*.sh` from this skill.
