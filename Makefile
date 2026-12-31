# Makefile — shortcuts for the whole project (run in WSL/Linux/macOS: `make help`).
# Local targets never touch AWS. [AWS] targets need `source ./env.sh` first.
# [AWS][$] targets create or destroy billable resources: run them only after an explicit "go".

SHELL := /usr/bin/env bash
.DEFAULT_GOAL := help
PY ?= python3
SINCE ?= 15m
# Hides 12-digit account IDs in command output (screenshots, recordings, transcripts)
MASK := sed -E 's/[0-9]{12}/************/g'
# Terraform targets refuse to run without the account guard exported by env.sh
TF_GUARD := test -n "$${TF_VAR_expected_account_id:-}" || { echo "ERROR: run 'source ./env.sh' first (account guard)"; exit 1; }

.PHONY: help check test dashboard analyze fmt app-run docker-build tf-validate \
        account-check env-local leftovers costs tf-plan tf-apply \
        cluster monitoring karpenter image deploy up \
        interrupt fis-interrupt terminate-node report cleanup cleanup-all

help: ## List the targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------- local, free, no AWS
check: ## All local checks: shell, Python + unit tests, YAML, kubeconform, terraform fmt, secrets
	@./scripts/local-checks.sh

test: ## Unit tests only
	$(PY) -B -m unittest discover -s tests -v

dashboard: ## Regenerate monitoring/dashboard-spot.json from monitoring/gen_dashboard.py
	$(PY) monitoring/gen_dashboard.py monitoring/dashboard-spot.json

analyze: ## Rebuild the session + campaign figures and derived tables offline (PY=~/.venvs/spot/bin/python, needs matplotlib)
	$(PY) scripts/analyze_session.py --data docs/data/s1
	$(PY) scripts/analyze_session.py --data docs/data/s2
	$(PY) scripts/analyze_session.py --campaign docs/data/s1 docs/data/s2

fmt: ## Format the Terraform files
	terraform -chdir=terraform fmt -recursive

app-run: ## Run the demo app locally on http://localhost:8080 (Ctrl+C shows the graceful drain)
	BIND_ADDRESS=127.0.0.1 PORT=8080 $(PY) app/app.py

docker-build: ## Build the app image locally (linux/amd64)
	docker build --platform linux/amd64 -t spot-demo:dev app/

tf-validate: ## terraform init (no backend) + validate: downloads the AWS provider, no AWS call
	terraform -chdir=terraform init -backend=false -input=false
	terraform -chdir=terraform validate

# ---------------------------------------------------------------- AWS, read-only
account-check: ## [AWS] Read-only readiness check: plan, SCPs, quotas, Spot/CreateFleet dry runs, IAM, EKS, FIS, budgets
	@./scripts/00-check-account.sh

env-local: ## [AWS] Write env.local.sh from STS (read-only call; never prints the full account ID)
	@./scripts/init-env-local.sh

leftovers: ## [AWS] Is anything from the project still running? Run at the START and END of every session
	@./scripts/check-leftovers.sh

costs: ## [AWS] Spot vs On-Demand prices + projection (read-only API calls; use PY=~/.venvs/spot/bin/python)
	$(PY) scripts/cost_analysis.py --region "$${AWS_DEFAULT_REGION:-us-east-1}" --nodes 10 --od-share 0.3

tf-plan: ## [AWS] terraform init + plan (writes terraform/tfplan, ignored by Git; account IDs masked)
	@$(TF_GUARD)
	terraform -chdir=terraform init -input=false
	set -o pipefail; terraform -chdir=terraform plan -out tfplan -no-color | $(MASK)

report: ## [AWS] Availability report: make report SINCE=10m  (or SINCE=<t0 printed by a test script>)
	./scripts/availability-report.sh $(SINCE)

# ---------------------------------------------------------------- AWS, billable ($)
tf-apply: ## [AWS][$] Apply the reviewed plan: ECR repository, FIS template (budgets only if enabled)
	@$(TF_GUARD)
	set -o pipefail; terraform -chdir=terraform apply -no-color tfplan | $(MASK)

cluster: ## [AWS][$] Phase 2: Karpenter stack + EKS cluster (~20 min) — billing starts
	./scripts/10-create-cluster.sh

monitoring: ## [AWS][$] Phase 3: Prometheus + Grafana
	./scripts/20-install-monitoring.sh

karpenter: ## [AWS][$] Phase 4: Karpenter + NodePools
	./scripts/30-install-karpenter.sh

image: ## [AWS][$] Phase 5a: build and push the image to ECR
	./scripts/40-build-push-image.sh

deploy: ## [AWS][$] Phase 5b: deploy the app + probe (test T1)
	./scripts/50-deploy-app.sh

up: cluster monitoring karpenter image deploy ## [AWS][$] Phases 2 to 5 in one go

interrupt: ## [AWS][$] Test T2: simulated Spot interruption (SQS)
	./scripts/simulate-spot-interruption.sh

fis-interrupt: ## [AWS][$] Test T3: real Spot interruption with AWS FIS
	./scripts/fis-interrupt.sh

terminate-node: ## [AWS][$] Test T4: brutal termination of a Spot node
	./scripts/terminate-node.sh

cleanup: ## [AWS][$] End of session: delete the cluster, then verify nothing is left
	./scripts/99-cleanup.sh

cleanup-all: ## [AWS][$] End of project: also delete the Terraform resources
	./scripts/99-cleanup.sh --all
