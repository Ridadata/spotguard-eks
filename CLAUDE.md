# CLAUDE.md — guide for AI agents working on this repository

**SpotGuard** (`spotguard-eks`): Kubernetes (Amazon EKS + Karpenter) on EC2 Spot, with interruption
tolerance and cost analysis.
School project (ENSAH, team Rida ADERKANE + Mohamed Amine EL ABIDI). Start with [README.md](README.md);
details are in [docs/](docs/).

## Non-negotiable rules

1. **The AWS account belongs to a friend who pays the bill.** Never run anything that creates, changes or
   deletes AWS resources, or that costs money, without the user's explicit **"go" for that exact command**.
   This covers:
   - `terraform apply/destroy`;
   - `eksctl create/delete`;
   - `helm install/upgrade/uninstall`;
   - `kubectl apply/delete/scale/patch` on a real cluster;
   - `docker push`;
   - AWS calls that create, delete, terminate, `send-message`, `start-experiment`, or request a quota increase;
   - scripts `10`, `20`, `30`, `40`, `50`, `99`, `simulate-*`, `terminate-*`, `fis-*`, and their `make` targets.

   `.claude/settings.json` forces a prompt for these.
2. Read-only AWS calls (describe/list/get, `make leftovers`, `make account-check`) are fine **once the user has
   confirmed the `ensah` profile works**.
3. Never use or ask for root credentials. Never print, paste or commit the account ID, access keys,
   `env.local.sh`, `terraform.tfvars`, tfstate/tfplan or kubeconfig.
4. Every AWS session ends with `make cleanup` printing **"RESULT: nothing left. ✅"**. If billable resources
   are running, keep reminding the user.
5. Never invent measurements. [docs/RESULTS.md](docs/RESULTS.md) cells stay empty until measured.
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
| All targets | `make help` |

**Windows Git Bash:** `python3` may be the Microsoft Store stub (use `python`), and `make` is not installed
(call the scripts directly). The scripts are meant to run in WSL2 Ubuntu.

## Repository map

- `app/app.py` — stdlib HTTP app (`/`, `/healthz`, `/readyz`, `/burn`, `/metrics`). `start_draining()` = graceful shutdown.
- `k8s/` — manifests; `20-deployment.yaml` is an envsubst template (`${ECR_REPO}`, `${IMAGE_TAG}`).
- `karpenter/nodepools.yaml` — EC2NodeClass `default` + NodePools `spot` / `on-demand` (template: `${CLUSTER_NAME}`, `${ALIAS_VERSION}`).
- `cluster/cluster.yaml` — eksctl config (template); `nodegroup-spot-mng.yaml` = comparison variant.
- `terraform/` — ECR, budgets (`alert_emails` list), least-privilege FIS template. Local state, one operator.
- `scripts/` — `NN-*.sh` phases; `99-cleanup.sh` + `check-leftovers.sh` (verified teardown); `lib/common.sh`
  (`require_aws`, `require_kube`, `confirm`, `die`); `local-checks.sh` (CI entry point); `cost_analysis.py`.
- `monitoring/` — kube-prometheus-stack values; `gen_dashboard.py` generates `dashboard-spot.json`.
- `tests/` — unit tests (stdlib `unittest`, loaded by file path).
- `docs/` — architecture, setup, runbook, testing, RESULTS, cost analysis, troubleshooting, deliverables, audit, journal.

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
- **New AWS resource:** tag it, and add it to `99-cleanup.sh` **and** `check-leftovers.sh`.
- **Docs** link to files instead of copying code; update docs in the same change.

## Definition of done

- `make check` passes locally. CI also runs shellcheck, kubeconform, gitleaks, `terraform validate` and the Docker build.
- Docs updated, no secret in the diff, PR template filled, small PR reviewed by the other member.

## Project skills and agents

| Name | Use |
|---|---|
| `/preflight` | Run and fix the local checks |
| `/aws-session-start` | Go/no-go checklist before an AWS session (read-only) |
| `/aws-session-end` | Verified cleanup + journal |
| `/record-results` | Turn test output into `docs/RESULTS.md` rows |
| `infra-reviewer` (subagent) | Review infra changes for cost leaks, missing tags or cleanup, unsafe actions |
