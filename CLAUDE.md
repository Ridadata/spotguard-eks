# CLAUDE.md — guide for AI agents working on this repository

**SpotGuard** (`spotguard-eks`): Kubernetes (Amazon EKS + Karpenter) on EC2 Spot, with interruption
tolerance and cost analysis.
School project (ENSAH, team Rida ADERKANE + Mohamed Amine EL ABIDI). Start with [README.md](README.md);
details are in [docs/](docs/).

## Non-negotiable rules

1. **The AWS account is Rida's personal account** (Free Tier credits first, then his own card; target spend
   $5–10, ceiling $20). Never run anything that creates, changes or deletes AWS resources, or that costs
   money, without the user's explicit **"go" for that exact command**.
   This covers:
   - `terraform apply/destroy`;
   - `eksctl create/delete`;
   - `helm install/upgrade/uninstall`;
   - `kubectl apply/delete/scale/patch` on a real cluster;
   - `docker push`;
   - AWS calls that create, delete, terminate, `send-message`, `start-experiment`, or request a quota increase;
   - scripts `10`, `20`, `30`, `40`, `50`, `99`, `simulate-*`, `terminate-*`, `fis-*`, and their `make` targets.

   `.claude/settings.json` forces a prompt for these.
2. Read-only AWS calls (describe/list/get, `make leftovers`, `make account-check`, `make env-local`) are fine
   **once the user has confirmed the `ensah` profile works**.
3. Never use or ask for root credentials. Never print, paste or commit the account ID, access keys,
   `env.local.sh`, `terraform.tfvars`, tfstate/tfplan or kubeconfig.
   - Authentication is `aws login` only: the user signs in (`aws login --profile ensah-login --remote`), and
     every tool uses profile `ensah`, a `credential_process` profile ([docs/setup.md](docs/setup.md)).
   - Never run `aws configure export-credentials`, never create access keys, never read `~/.aws/login/cache`.
   - Never change the billing plan, buy anything or request a quota increase: the user does that.
4. Every AWS session ends with `make cleanup` printing **"RESULT: nothing left. ✅"**. If billable resources
   are running, keep reminding the user.
5. Never invent measurements. [docs/RESULTS.md](docs/RESULTS.md) cells stay empty until measured. Label every
   number as MEASURED, CALCULATED or PROJECTION ([docs/analysis-s1.md](docs/analysis-s1.md)). Billing figures
   from AWS are "MEASURED (AWS-reported)": account-level, rounded, provisional, and never merged with the
   CALCULATED costs.
6. English everywhere (code, comments, docs, commit messages).
7. Git:
   - Work on `feat/`, `fix/` or `docs/` branches with PRs; never push to `main`.
   - Use Conventional Commits.
   - Never `--no-verify`; never set `core.hooksPath`.
   - Do not add AI co-author trailers: the user's global commit-msg hook removes them.

## Commands

| Task | Command |
|---|---|
| Every local check (no AWS) | `make check`, or `./scripts/local-checks.sh` where `make` is missing |
| Unit tests | `make test` (= `python3 -B -m unittest discover -s tests -v`) |
| Regenerate the Grafana dashboard (a test fails if forgotten) | `make dashboard` |
| Format Terraform | `make fmt` |
| Run the app locally | `make app-run` |
| AWS sign-in (the user runs it in WSL, once per 12 h) | `aws login --profile ensah-login --remote` |
| Write `env.local.sh` from STS (read-only, ID never printed) | `make env-local` |
| Read-only account readiness check (PASS/FAIL/BLOCKED) | `make account-check` |
| All targets | `make help` |

**Windows Git Bash:** `python3` may be the Microsoft Store stub (use `python`), and `make` is not installed
(call the scripts directly). The AWS tooling runs in WSL2 Ubuntu. On a Windows machine, WSL can use the
Windows working copy (`/mnt/c/...`): then run git from Windows only.

## Repository map

- `app/app.py` — stdlib HTTP app (`/`, `/healthz`, `/readyz`, `/burn`, `/metrics`). `start_draining()` = graceful shutdown.
- `k8s/` — manifests; `20-deployment.yaml` is an envsubst template (`${ECR_REPO}`, `${IMAGE_TAG}`).
- `karpenter/nodepools.yaml` — EC2NodeClass `default` + NodePools `spot` / `on-demand` (template: `${CLUSTER_NAME}`, `${ALIAS_VERSION}`).
- `cluster/cluster.yaml` — eksctl config (template); `nodegroup-spot-mng.yaml` = comparison variant.
- `terraform/` — ECR, optional budgets (`enable_account_budget`, `alert_emails`), least-privilege FIS template.
  Local state, one operator.
- `iam/` — IAM policies for the operator user (`spotguard-operator-policy.json` + `spotguard-guardrails-policy.json`),
  attached by the user in the console; `tests/test_iam_policies.py` checks them.
- `scripts/` — `NN-*.sh` phases; `00-check-account.sh` (read-only readiness check); `init-env-local.sh`;
  `99-cleanup.sh` + `check-leftovers.sh` (verified teardown); `lib/common.sh` (`require_aws`, `require_kube`,
  `confirm`, `die`); `local-checks.sh` (CI entry point); `cost_analysis.py`; `observe.sh` (read-only session
  helpers: gate, watch, window, capture, panes); `export_prometheus.py` (dashboard series before deletion);
  `analyze_session.py` (offline figures from `docs/data/<session>/meta.json`, `--campaign` across sessions,
  `make analyze`).
- `monitoring/` — kube-prometheus-stack values; `gen_dashboard.py` generates `dashboard-spot.json`.
- `tests/` — unit tests (stdlib `unittest`, loaded by file path).
- `docs/` — architecture, setup, runbook, testing, RESULTS, cost analysis, troubleshooting, deliverables, audit, journal;
  `analysis-s1.md`, `analysis-s2.md` (+ campaign comparison and billing reconciliation), `sessions.md`;
  `data/s1/`, `data/s2/` (ID-free measured datasets), `data/campaign/billing/` (Cost Explorer export: account-level,
  provisional; calculated costs kept separately), `data/campaign/` and `figures/{s1,s2,campaign}/` (generated, 300 dpi).
- Raw session exports with account IDs (events, Karpenter and eksctl logs) stay in `results/` and its archive.
  Only **masked copies** go to Git, in `docs/data/<session>/raw/exports/`: every 12-digit account ID becomes
  `************` and the EKS endpoint/OIDC hashes become `<cluster-hash>`. Rescan before committing.
- Screenshots go to `docs/figures/<session>/screenshots/`. Check each one for the account ID first (AWS console
  top bar, `sts` output, ECR URLs) and black it out.

## Invariants (keep them consistent across code and docs)

- **Names:**
  - cluster `spotguard`, Region `us-east-1`, namespace `demo`;
  - app `spot-demo` on container port 8080 / Service port 80;
  - SQS queue = cluster name.
- **NodePools:** `spot` (weight 100, `limits.cpu` 4) and `on-demand` (weight 10, limit 2); `instance-cpu` stays `["2"]`.
- **Labels and tags:**
  - `role=system` = On-Demand system node; `workload=apps` = Karpenter nodes;
  - `project=spotguard` on every billable resource.
- **Versions** pinned in `env.sh`: K8s 1.36, Karpenter 1.15.3, kube-prometheus-stack 94.3.0.
- **Probe log format** `HH:MM:SS OK pod=… capacity=…` or `HH:MM:SS FAIL` (parsed by `availability-report.sh`).
- **Scripts:**
  - start with `set -euo pipefail` (cleanup/check: `-uo`), source `scripts/lib/common.sh` and call the guards;
  - billable or destructive steps call `confirm` (`ASSUME_YES=1` only after the user's go).
- **New AWS resource:** tag it, add it to `99-cleanup.sh` **and** `check-leftovers.sh`, and to
  `iam/spotguard-operator-policy.json` when it needs a new action or resource name.
- **Budgets:** the user's budgets live in the console (`SpotGuard-*`): never duplicate them
  (`enable_account_budget = false` in the user's tfvars), never modify or delete them. Budgets measure the
  cost **before** credits, otherwise they never alert.
- **Docs** link to files instead of copying code; update docs in the same change.

## Definition of done

- `make check` passes locally. CI also runs shellcheck, kubeconform, gitleaks, `terraform validate` and the Docker build.
- Docs updated, no secret in the diff, PR template filled, small PR.
- Review: while Rida works alone (since 2026-12-05), squash-merge after green CI without waiting for a review;
  Amine's review is optional. Still never push to `main` directly.

## Project skills and agents

| Name | Use |
|---|---|
| `/preflight` | Run and fix the local checks |
| `/aws-session-start` | Go/no-go checklist before an AWS session (read-only) |
| `/aws-session-end` | Verified cleanup + journal |
| `/record-results` | Turn test output into `docs/RESULTS.md` rows |
| `infra-reviewer` (subagent) | Review infra changes for cost leaks, missing tags or cleanup, unsafe actions |
