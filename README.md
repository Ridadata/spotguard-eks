<div align="center">

# SpotGuard

### Interruption-tolerant, cost-optimised Kubernetes on Amazon EC2 Spot

**Amazon EKS · Karpenter · chaos-tested with AWS FIS · measured with Prometheus & Grafana**

[![CI](https://github.com/Ridadata/spotguard-eks/actions/workflows/ci.yaml/badge.svg)](https://github.com/Ridadata/spotguard-eks/actions/workflows/ci.yaml)
![Amazon EKS](https://img.shields.io/badge/Amazon%20EKS-1.36-FF9900?logo=amazoneks&logoColor=white)
![Karpenter](https://img.shields.io/badge/Karpenter-1.15.3-4B32C3)
![Terraform](https://img.shields.io/badge/Terraform-%E2%89%A51.6-7B42BC?logo=terraform&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus%20%2B%20Grafana-kube--prometheus--stack-E6522C?logo=prometheus&logoColor=white)

ENSAH · Data Engineering · *Cloud Computing, DataOps & MLOps* (Pr. H. ROUTAIB) · 2026/2027
**Team:** Rida ADERKANE · Mohamed Amine EL ABIDI

</div>

---

## Overview

Spot Instances sell spare Amazon EC2 capacity at up to 90 % off the On-Demand price, but AWS can reclaim
them with a **2-minute notice**. **SpotGuard** shows how to run containerised applications on Spot **without
losing requests**, and measures how much it saves.

- **Amazon EKS** cluster created with **eksctl**; application nodes provisioned on demand by **Karpenter**
  on diversified Spot capacity, with automatic **On-Demand fallback**.
- **Interruption tolerance in layers:** EventBridge → SQS → Karpenter (taint, drain, replace before the
  reclaim), PodDisruptionBudget, graceful shutdown, readiness gates, critical components on On-Demand.
- **Proof, not claims:** an availability probe (≈ 2 req/s), chaos tests (simulated and real AWS FIS
  interruptions), Prometheus/Grafana dashboards and a Spot vs On-Demand cost analysis.
- **Everything as code:** Terraform, eksctl, Helm, Kubernetes manifests, scripts and CI; full teardown
  verified by a read-only leftover check.

### Results

| Metric | Target | Measured |
|---|---|---|
| Availability during a Spot interruption (T2/T3) | ≥ 99.9 % | `[X] %` |
| Time to replace an interrupted node | ~1 min | `[Z] s` |
| Savings on application nodes vs. all On-Demand | > 50 % | `[Y] %` |
| Resources left after cleanup | 0 | `[verified by make leftovers]` |

> Placeholders are filled from the test campaign: see [docs/testing.md](docs/testing.md) and [docs/RESULTS.md](docs/RESULTS.md).

---

## Architecture

```mermaid
flowchart LR
  dev["Workstation<br/>(WSL2 / Linux / macOS)"] -->|eksctl · helm · kubectl| eks
  dev -->|terraform| tf["ECR · Budgets · FIS template"]
  subgraph aws["AWS account — us-east-1"]
    eb["EventBridge<br/>Spot interruption · rebalance · state change"] --> sqs["SQS queue"]
    subgraph eks["EKS 1.36 — public subnets, no NAT gateway"]
      sys["System node (On-Demand t3.large)<br/>Karpenter · Prometheus · Grafana · probe"]
      spot["NodePool spot (weight 100)<br/>c/m/r .large · limit 4 vCPU"]
      od["NodePool on-demand (weight 10)<br/>fallback · limit 2 vCPU"]
    end
    sqs --> sys
    sys -->|CreateFleet<br/>price-capacity-optimized| spot
    sys -.->|fallback| od
  end
```

When EC2 announces an interruption, Karpenter receives the message through SQS, cordons and drains the node
one pod at a time (PDB), and launches a replacement **in parallel**, so the new node is ready before the old
one is reclaimed. Details, sequence diagram and design decisions: [docs/architecture.md](docs/architecture.md).

---

## Tech stack

| Area | Tool | Version | Role |
|---|---|---|---|
| Kubernetes | Amazon EKS | 1.36 | Managed control plane |
| Cluster lifecycle | eksctl | ≥ 0.230 | VPC, cluster, system node group, add-ons, Pod Identity |
| Node autoscaling | Karpenter | 1.15.3 | Spot provisioning, interruption handling, consolidation |
| Infrastructure as code | Terraform (AWS provider `~> 6.0`) | ≥ 1.6 | ECR, budgets, AWS FIS experiment template |
| Containers | Docker → Amazon ECR | — | `spot-demo` image (`linux/amd64`, non-root) |
| Observability | kube-prometheus-stack | 94.3.0 | Prometheus, Grafana, dashboards as code |
| Chaos engineering | AWS FIS + SQS injection | — | Real and simulated Spot interruptions |
| CI | GitHub Actions | — | shellcheck, unit tests, kubeconform, terraform validate, gitleaks, Docker build |

---

## Repository layout

```text
.
├── app/                 Demo web app (Python stdlib) + Dockerfile
├── cluster/             eksctl cluster config (+ managed Spot node group variant)
├── karpenter/           EC2NodeClass + Spot / On-Demand NodePools
├── k8s/                 Namespace, RBAC, Deployment, Service, PDB, PodMonitor, probe, HPA, test workloads
├── monitoring/          kube-prometheus-stack values + Grafana dashboard generator
├── terraform/           ECR, optional budgets, least-privilege AWS FIS template
├── iam/                 Operator IAM policies (scoped permissions + guardrails) for the aws-login user
├── scripts/             Deployment phases, chaos tests, reports, cleanup, checks (lib/ = shared guards)
├── tests/               Unit tests (stdlib unittest)
├── docs/                Architecture, setup, runbook, testing, costs, deliverables, audit
├── .github/             CI workflow + pull request template
├── .claude/             Claude Code team settings and project skills (see CLAUDE.md)
├── Makefile             `make help` lists every task
└── env.sh               Shared variables + AWS identity guard (`source ./env.sh`)
```

---

## Getting started

### 1. Local checks — no AWS account needed

```bash
make check        # shell syntax + shellcheck, Python syntax + unit tests, YAML, kubeconform, terraform fmt, secrets
make app-run      # demo app on http://localhost:8080 (Ctrl+C shows the graceful drain)
make docker-build # container image (linux/amd64)
```

Workstation setup (WSL2 Ubuntu, tool versions, install commands): **[docs/setup.md](docs/setup.md)**.

### 2. AWS session

> [!WARNING]
> The project runs on a personal AWS account: Free Tier credits first, then a real card. Every command
> that creates, changes or deletes a resource must be **explicitly approved** before it runs, and **every
> session ends with `make cleanup`**. The full stack costs about **$0.28/hour**; a forgotten cluster costs
> ~$200/month.

```bash
aws login --profile ensah-login --remote   # every 12 h: temporary credentials, no access keys (docs/setup.md)
make account-check                     # once: read-only readiness check (plan, SCPs, quotas, CreateFleet, IAM, budgets)
make env-local                         # once: env.local.sh from STS (the account ID is never printed)
source ./env.sh                        # every terminal: variables + identity guard (profile, account, never root)
make leftovers                         # read-only: nothing must be running before you start
make tf-plan && make tf-apply          # once: ECR, FIS template (budgets optional: no duplicate of console budgets)
make up                                # phases 2-5: cluster, monitoring, Karpenter, image, app (~30 min)
make interrupt && make report SINCE=<t0 printed by the script>   # test T2
make cleanup                           # MANDATORY: deletes everything, then verifies nothing is left
```

Account type, IAM user and authentication: **[docs/setup.md](docs/setup.md)**. Step-by-step operations,
checks and screenshots to take: **[docs/runbook.md](docs/runbook.md)**.

---

## Interruption tests

| Test | What happens | Expected outcome |
|---|---|---|
| **T1** Provisioning | 6 pods Pending → Karpenter launches 2 Spot nodes | Nodes Ready in ~1 min, 3 pods each |
| **T2** Simulated interruption | Interruption message injected into the SQS queue | Drain + replacement, probe stays at 100 % |
| **T3** Real interruption | AWS FIS interrupts one Spot instance | Same as T2, end to end with EC2 |
| **T4** Brutal loss | Instance terminated without notice | Some failed requests: the baseline that shows the notice matters |
| **T5** Fallback | Spot limit reached → On-Demand node, then consolidation | Automatic fallback and return to Spot |
| **T6** Autoscaling *(optional)* | HPA + Karpenter under CPU load | Scale-out capped by the NodePool limits |

Protocols, measurements and result tables: **[docs/testing.md](docs/testing.md)**.

---

## Cost

| Item (us-east-1) | $/hour |
|---|---|
| EKS control plane (standard support) | 0.100 |
| System node t3.large On-Demand | 0.083 |
| 2 Spot application nodes (`.large`) | ≈ 0.070 |
| Public IPv4 + EBS gp3 | ≈ 0.023 |
| **Total while running** | **≈ 0.28** |

`make costs` measures live Spot and On-Demand prices and projects a 10-node cluster. Grafana shows the live
hourly cost and savings. Method and discussion: **[docs/cost-analysis.md](docs/cost-analysis.md)**.

---

## Safety and cost controls

- **Temporary credentials only:** an IAM user signs in with `aws login` (MFA); no access keys exist. Its
  permissions are scoped to the project's resource names, with explicit denies on purchases and on every
  region but `us-east-1` ([iam/](iam/)).
- **Identity guard** (`env.sh`, `scripts/lib/common.sh`): every script refuses root credentials, the wrong
  account (`EXPECTED_ACCOUNT_ID`) and the wrong kubectl context.
- **Hard caps:** NodePool `limits.cpu` and the account's vCPU quotas bound what Karpenter can launch.
- **Budgets:** measured **before credits**, so alerts fire even while credits pay the bill. They can live in
  the console or come from Terraform (`enable_account_budget`), never both. A budget is an alert, not a limit.
- **Tagging:** every taggable billable resource carries `project=spotguard` (eksctl, Karpenter,
  Terraform, the CloudFormation stack and FIS experiments).
- **Verified teardown:** `make cleanup` deletes in dependency order, with fallbacks, and ends with
  `scripts/check-leftovers.sh`, which exits non-zero if anything remains.
- **Least privilege:** the FIS role can only interrupt this cluster's Spot nodes; the app's RBAC is `get nodes`.

---

## Documentation

| Document | Content |
|---|---|
| [docs/background.md](docs/background.md) | Spot Instances, EKS, Karpenter, comparison of approaches |
| [docs/architecture.md](docs/architecture.md) | Diagrams, interruption sequence, design decisions, sizing vs quotas |
| [docs/setup.md](docs/setup.md) | Workstation (WSL2) and AWS account readiness |
| [docs/runbook.md](docs/runbook.md) | Phases 0–9, session start/end checklists |
| [docs/testing.md](docs/testing.md) | Test campaign T1–T6 |
| [docs/RESULTS.md](docs/RESULTS.md) | Tables to fill during the tests |
| [docs/cost-analysis.md](docs/cost-analysis.md) | Cost model, script, Grafana, Cost Explorer |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Symptoms, causes, fixes |
| [docs/deliverables.md](docs/deliverables.md) | Report outline, slides, video script, defense Q&A, final checklist |
| [docs/AUDIT_AND_PLAN.md](docs/AUDIT_AND_PLAN.md) | Pre-AWS audit, findings and delivery plan |
| [docs/JOURNAL.md](docs/JOURNAL.md) | Session log (timestamps, costs, issues) |
| [docs/references.md](docs/references.md) | Sources |

---

## Contributing

Branches `feat/…`, `fix/…`, `docs/…`; Conventional Commits; small pull requests reviewed by the other team
member; CI green before squash-merge. See **[CONTRIBUTING.md](CONTRIBUTING.md)**. AI-assisted work follows
**[CLAUDE.md](CLAUDE.md)**.
