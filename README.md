<div align="center">

# SpotGuard

### Interruption-tolerant, cost-optimised Kubernetes on Amazon EC2 Spot

**Amazon EKS · Karpenter · chaos-tested with AWS FIS · measured with Prometheus & Grafana**

[![CI](https://github.com/Ridadata/spotguard-eks/actions/workflows/ci.yaml/badge.svg)](https://github.com/Ridadata/spotguard-eks/actions/workflows/ci.yaml)
![Amazon EKS](https://img.shields.io/badge/Amazon%20EKS-1.36-FF9900?logo=amazoneks&logoColor=white)
![Karpenter](https://img.shields.io/badge/Karpenter-1.15.3-4B32C3)
![Terraform](https://img.shields.io/badge/Terraform-%E2%89%A51.6-7B42BC?logo=terraform&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus%20%2B%20Grafana-kube--prometheus--stack-E6522C?logo=prometheus&logoColor=white)
![Status](https://img.shields.io/badge/status-tests%20complete-brightgreen)

ENSAH · Data Engineering · *Cloud Computing, DataOps & MLOps* (Pr. H. ROUTAIB) · 2026/2027<br/>
**Team:** Rida ADERKANE · Mohamed Amine EL ABIDI

[Overview](#overview) · [Architecture](#architecture) · [Quick start](#quick-start) · [Tests](#interruption-tests) ·
[Cost](#cost) · [Safety](#safety-and-cost-controls) · [Limitations](#known-limitations) · [Docs](#documentation)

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

| Metric | Target | Measured (Sessions 1 and 2, 2026-12-05/06) |
|---|---|---|
| Availability during a Spot interruption with notice (T2 ×3, T3 with AWS FIS, **R1: a real AWS reclaim**) | ≥ 99.9 % | **100 %** in all 5 runs, 0 failed requests |
| Replacement node Ready after the interruption notice | ~1 min | **33–43 s**; old node gone 79–92 s after the notice, before the 120 s reclaim |
| Same loss **without** notice (T4 baseline) | – | 99.83 % over the fixed 300 s window (99.82 % over the availability-report window), 1 failed request, 3 of 6 pods for ~60 s |
| Autoscaling under load (T6: HPA + Karpenter) | scale out, stay within limits | 6 → 11 pods, 1 On-Demand fallback node, NodePool limits held, **0 failed requests** in 2 936 |
| Savings on application nodes vs. all On-Demand | > 50 % | **67.6 % / 68.8 %** (live, S1 / S2); whole cluster 29.7 % / 31.1 % (calculated) |
| Resources left after cleanup | 0 | **0** after each session, verified twice by `make leftovers` |
| Cost of the two test sessions | covered by the credits | **$0.62** AWS-reported before credits, **$0 net** (provisional, account-level); $0.74 calculated |

> Details, figures and data classes (measured / calculated / projection): [docs/RESULTS.md](docs/RESULTS.md),
> [docs/analysis-s1.md](docs/analysis-s1.md) and [docs/analysis-s2.md](docs/analysis-s2.md) (with the comparison of
> all 6 interruption runs).

<p align="center">
  <a href="docs/figures/campaign/c2-milestones-all-interruptions.png"><img src="docs/figures/campaign/c2-milestones-all-interruptions.png"
     alt="Milestones of the 6 interruption runs: notice, detection, replacement node Ready and old node gone, in seconds after the notice" width="49%"></a>
  <a href="docs/figures/s2/a6-t6-autoscaling.png"><img src="docs/figures/s2/a6-t6-autoscaling.png"
     alt="T6: HPA replicas, Spot and On-Demand nodes and Pending pods during the load test, with the real interruption R1" width="49%"></a>
  <br/>
  <a href="docs/figures/s2/screenshots/05-r1-real-interruption-and-t6-scale-out-panes.png"><img src="docs/figures/s2/screenshots/05-r1-real-interruption-and-t6-scale-out-panes.png"
     alt="Live terminal panes during R1, a genuine AWS Spot reclaim: nodes, availability probe, NodeClaims and HPA, Karpenter decisions" width="98%"></a>
</p>
<p align="center"><sub>
  Milestones of all 6 interruption runs (MEASURED) · T6 autoscaling with NodePool limits as a cost guardrail ·
  live capture of R1, a <b>genuine</b> AWS Spot reclaim handled with 0 failed requests.
  More: <a href="docs/figures/">docs/figures/</a>.
</sub></p>

### Project status

| Area | Status |
|---|---|
| Application, Kubernetes manifests, Karpenter NodePools, eksctl config, Terraform | ✅ done, validated in CI |
| Safety tooling: identity guards, verified cleanup, leftover check, read-only account check | ✅ done |
| AWS account readiness (IAM operator user, `aws login`, quotas, Spot permissions) | ✅ done (72 PASS) |
| Test campaign T1–T5 and measurements (Session 1) | ✅ done, cleanup verified |
| T2 run 3 and T6 autoscaling (Session 2) | ✅ done, cleanup verified (plus a genuine Spot interruption, handled with 0 failures) |
| Billing check (Cost Explorer, 2026-12-07) | ✅ $0.62 before credits, $0 net; provisional until the December invoice |
| Report figures and evidence | ✅ figures generated from the measured data ([docs/figures/](docs/figures/)), session screenshots ([docs/figures/s2/screenshots/](docs/figures/s2/screenshots/)), masked raw logs ([docs/data/](docs/data/)) |
| Technical freeze | ✅ release `v1.0.0` (2026-12-07): no further infrastructure change or experiment |
| Video (from the Session 2 recordings; Session 3 only if a gap remains), report, slides | ⏳ in progress |

---

## Architecture

<p align="center">
  <a href="docs/images/spotguard-architecture.png">
    <img src="docs/images/spotguard-architecture.png"
         alt="SpotGuard AWS architecture: EKS in us-east-1 with an On-Demand system node group running Karpenter, Prometheus, Grafana and the availability probe; a Spot NodePool and an On-Demand fallback NodePool; EventBridge and SQS deliver Spot interruption notices; ECR, CloudFormation, Budgets and AWS FIS around the cluster"
         width="100%">
  </a>
</p>

- **Cluster:** Amazon EKS 1.36 in `us-east-1`, in an eksctl VPC with 2 Availability Zones. Every node runs in the
  public subnets; the private subnets that eksctl also creates stay unused (no NAT gateway, so no hourly NAT cost).
- **System node group:** one On-Demand `t3.large`. It runs what must never be interrupted: Karpenter,
  Prometheus, Grafana and the availability probe.
- **Application nodes:** created on demand by Karpenter with **EC2 CreateFleet** (*price-capacity-optimized*).
  - NodePool `spot`: weight 100, `c`/`m`/`r` `.large` types, limit 4 vCPU.
  - NodePool `on-demand`: weight 10, limit 2 vCPU, used only when Spot capacity or the Spot limit runs out.
- **Interruption path:** Amazon EC2 (or AWS FIS during tests) → **EventBridge** rules → **SQS** queue
  `spotguard` → Karpenter controller.
- **Provisioning:**
  - Terraform creates the ECR repository and the AWS FIS experiment template (budgets are optional).
  - `make cluster` deploys Karpenter's official CloudFormation stack (IAM roles, SQS queue, EventBridge rules),
    then the EKS cluster with eksctl.

### How a Spot interruption is handled

| Time (design target) | What happens |
|---|---|
| **0 s** | EC2 sends the **2-minute Spot interruption warning** (in tests: AWS FIS, or a message injected into SQS) |
| ~1 s | EventBridge forwards it to the SQS queue; Karpenter reads it |
| a few s | Karpenter taints the node and launches a **replacement in parallel** (Spot first, On-Demand fallback) |
| ~1 min | The replacement node is Ready; pods are drained **one at a time** (PDB `maxUnavailable: 1`) |
| per pod | Readiness turns to 503, `preStop` waits 5 s, the Service sends traffic only to Ready pods |
| **120 s** | EC2 reclaims the instance: no request should be lost (target ≥ 99.9 % availability) |

Sequence diagram, component placement, design decisions and sizing against the quotas:
**[docs/architecture.md](docs/architecture.md)**.

---

## Tech stack

| Area | Tool | Version | Role |
|---|---|---|---|
| Kubernetes | Amazon EKS | 1.36 | Managed control plane |
| Cluster lifecycle | eksctl | ≥ 0.230 | VPC, cluster, system node group, add-ons, Pod Identity |
| Node autoscaling | Karpenter | 1.15.3 | Spot provisioning, interruption handling, consolidation |
| Infrastructure as code | Terraform (AWS provider `~> 6.0`) | ≥ 1.6 | ECR, AWS FIS experiment template, optional budgets |
| Containers | Docker → Amazon ECR | — | `spot-demo` image (`linux/amd64`, non-root) |
| Observability | kube-prometheus-stack | 94.3.0 | Prometheus, Grafana, dashboards as code |
| Chaos engineering | AWS FIS + SQS injection | — | Real and simulated Spot interruptions |
| Access | AWS IAM + `aws login` | AWS CLI ≥ 2.32 | Temporary credentials, scoped operator policies, guardrails |
| CI | GitHub Actions | — | shellcheck, unit tests, kubeconform, terraform validate, gitleaks, Docker build |

---

## Quick start

### 1. Local checks: no AWS account needed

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

| Item (us-east-1) | Design estimate, $/h (before the sessions) | As run, $/h (Session 1, 12:23 UTC) |
|---|---|---|
| EKS control plane (standard support) | 0.100 | 0.1000 (CALCULATED, list price) |
| System node t3.large On-Demand | 0.083 | 0.0832 (CALCULATED, list price) |
| 2 Spot application nodes (`.large`) | ≈ 0.070 | **0.0523** (MEASURED, Karpenter price estimates) |
| Public IPv4 + EBS gp3 | ≈ 0.023 | 0.0227 (CALCULATED, list prices) |
| **Total while running** | **≈ 0.28** | **0.2582** (CALCULATED) |

- **Session 1:** cluster lifetime 1 h 23 min, **≈ $0.37 calculated**, **$0.25 AWS-reported**.
- **Session 2:** 1 h 44 min, **≈ $0.37 calculated**, **$0.37 AWS-reported**.
- AWS-reported means Cost Explorer before credits: account-level, rounded and provisional. The $0.62 was fully
  covered by the promotional credits ($0 net). Reconciliation:
  [docs/analysis-s2.md §11](docs/analysis-s2.md#11-calculated-vs-aws-reported-cost-campaign).
- **Not created at all:** NAT gateway, load balancer, CloudWatch Logs, persistent volumes, paid FIS reports.
- `make costs` measures live Spot and On-Demand prices and projects a 10-node cluster; Grafana shows the live
  hourly cost and savings.

Method and discussion: **[docs/cost-analysis.md](docs/cost-analysis.md)**.

---

## Safety and cost controls

- **Temporary credentials only:** an IAM user signs in with `aws login` (MFA); no access keys exist. Its
  permissions are scoped to the project's resource names, with explicit denies on purchases and on every
  region but `us-east-1` ([iam/](iam/)).
- **Identity guard** (`env.sh`, `scripts/lib/common.sh`): every script refuses root credentials, the wrong
  account (`EXPECTED_ACCOUNT_ID`) and the wrong kubectl context; Terraform refuses any other account.
- **Hard caps:** NodePool `limits.cpu` and the account's vCPU quotas bound what Karpenter can launch.
- **Budgets:** measured **before credits**, so alerts fire even while credits pay the bill. They can live in
  the console or come from Terraform (`enable_account_budget`), never both. A budget is an alert, not a limit.
- **Tagging:** every taggable billable resource carries `project=spotguard` (eksctl, Karpenter,
  Terraform, the CloudFormation stack and FIS experiments).
- **Verified teardown:** `make cleanup` deletes in dependency order, with fallbacks, and ends with
  `scripts/check-leftovers.sh`, which exits non-zero if anything remains.
- **Least privilege:** the FIS role can only interrupt this cluster's Spot nodes; the app's RBAC is `get nodes`.

---

## Known limitations

- **Small samples:** two sessions, one region (`us-east-1`), `.large` nodes, about 2 requests/s. T2 ran 3 times;
  T3, T4 and the real interruption R1 once each. The results show the mechanism works; they are not statistics.
- **Savings source:** the 67.6 % / 68.8 % come from Karpenter's live price estimates (MEASURED). The bill was read
  by service, not by purchase option, so it does not split Spot from On-Demand.
- **Billing figures:** AWS-reported, account-level (not filtered on the project tag), rounded and provisional
  until the December invoice. The FIS charge we calculated does not appear; the cause is not determined.
- **Demonstration design, not production:** public subnets without NAT and a single On-Demand system node.
  Production would use private subnets and at least two system nodes.
- **Future work (deferred hardening):**
  - CI actions pinned by commit SHA, tool downloads with verified checksums, base image and add-ons pinned by
    digest or version;
  - IAM narrowed from `eks:*` / `fis:*` to the cluster and template;
  - immutable ECR tags;
  - figure regeneration in CI;
  - node public IP addresses masked in the exports and a licence, if the repository becomes public.

Details: [docs/analysis-s2.md §9–11](docs/analysis-s2.md), [docs/architecture.md](docs/architecture.md).

---

## Repository layout

```text
.
├── app/                 Demo web app (Python stdlib) + Dockerfile
├── cluster/             eksctl cluster config (+ managed Spot node group variant)
├── karpenter/           EC2NodeClass + Spot / On-Demand NodePools
├── k8s/                 Namespace, RBAC, Deployment, Service, PDB, PodMonitor, probe, HPA, test workloads
├── monitoring/          kube-prometheus-stack values + Grafana dashboard generator
├── terraform/           ECR, AWS FIS template, optional budgets
├── iam/                 Operator IAM policies (scoped permissions + guardrails) for the aws-login user
├── scripts/             Deployment phases, chaos tests, reports, cleanup, checks (lib/ = shared guards)
├── tests/               Unit tests (stdlib unittest)
├── docs/                Architecture, setup, runbook, testing, costs, deliverables, audit (images/ = diagrams)
├── .github/             CI workflow + pull request template
├── .claude/             Claude Code team settings and project skills (see CLAUDE.md)
├── Makefile             `make help` lists every task
└── env.sh               Shared variables + AWS identity guard (`source ./env.sh`)
```

---

## Documentation

| Document | Content |
|---|---|
| [docs/background.md](docs/background.md) | Spot Instances, EKS, Karpenter, comparison of approaches |
| [docs/architecture.md](docs/architecture.md) | Diagrams, interruption sequence, design decisions, sizing vs quotas |
| [docs/setup.md](docs/setup.md) | Workstation (WSL2), AWS account type, IAM user, `aws login`, readiness check |
| [docs/runbook.md](docs/runbook.md) | Phases 0–9, session start/end checklists |
| [docs/testing.md](docs/testing.md) | Test campaign T1–T6 |
| [docs/RESULTS.md](docs/RESULTS.md) | Measured results, test by test |
| [docs/analysis-s1.md](docs/analysis-s1.md) | Session 1 analysis: T2/T3/T4 comparison, Spot vs fallback, costs, figures |
| [docs/analysis-s2.md](docs/analysis-s2.md) | Session 2 analysis: T2 repeatability, the real Spot interruption, T6 autoscaling, campaign conclusion |
| [docs/sessions.md](docs/sessions.md) | Session status and plans; when an optional Session 3 (video) is still needed |
| [docs/cost-analysis.md](docs/cost-analysis.md) | Cost model, demonstration estimate, script, Grafana, Cost Explorer |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Symptoms, causes, fixes |
| [docs/deliverables.md](docs/deliverables.md) | Report outline, slides, video script, defense Q&A, final checklist |
| [docs/AUDIT_AND_PLAN.md](docs/AUDIT_AND_PLAN.md) | Historical (pre-AWS, 2026-11-30 to 12-04): audits, findings, readiness gates and the initial delivery plan |
| [docs/JOURNAL.md](docs/JOURNAL.md) | Session log (timestamps, costs, issues) |
| [docs/references.md](docs/references.md) | Sources |

---

## Team

| Member | GitHub | Main areas |
|---|---|---|
| Rida ADERKANE | [@Ridadata](https://github.com/Ridadata) | AWS account and IAM, safety guards, cleanup, Terraform, eksctl, Karpenter; tests T2–T4 |
| Mohamed Amine EL ABIDI | [@mohamedamineelabidi](https://github.com/mohamedamineelabidi) | Application, Kubernetes manifests, monitoring, CI, cost analysis; tests T1, T5, T6 |

Supervised by **Pr. H. ROUTAIB**, ENSAH, module *Cloud Computing, DataOps & MLOps*.

## Contributing

Branches `feat/…`, `fix/…`, `docs/…`; Conventional Commits; small pull requests reviewed by the other team
member; CI green before squash-merge. See **[CONTRIBUTING.md](CONTRIBUTING.md)**. AI-assisted work follows
**[CLAUDE.md](CLAUDE.md)**.
