<p align="center">
  <img width="100%" src="docs/images/spotguard.svg" alt="SpotGuard on Amazon EKS. During a real EC2 reclaim, Karpenter detected the warning after 3.1 seconds, the replacement was ready after 42.7 seconds, and the old node was gone after 88.8 seconds.">
</p>

<p align="center">
  <a href="https://github.com/Ridadata/spotguard-eks/actions/workflows/ci.yaml"><img src="https://github.com/Ridadata/spotguard-eks/actions/workflows/ci.yaml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/Amazon_EKS-1.36-ffac48?labelColor=10263c" alt="Amazon EKS 1.36">
  <img src="https://img.shields.io/badge/Karpenter-1.15.3-56dfc2?labelColor=10263c" alt="Karpenter 1.15.3">
  <img src="https://img.shields.io/badge/Terraform-1.6%2B-b4a4ff?labelColor=10263c" alt="Terraform 1.6 or later">
</p>

<p align="center">
  <b><a href="#demo">Demo</a> · <a href="docs/SpotGuard.pdf">Presentation (PDF)</a> · <a href="#results">Results</a> · <a href="#architecture">Architecture</a> · <a href="#quick-start">Quick start</a> · <a href="#documentation">Docs</a></b>
</p>

# SpotGuard

What happens when AWS takes back a Spot instance **while your application is scaling up**?

During our second EKS test session, EC2 reclaimed a worker 40 seconds into a load test. Karpenter launched a new Spot worker and added On-Demand capacity for the extra pods. **All 562 probe requests succeeded** in the five minutes after the warning.

## Demo

[![Accelerated demo showing the interruption path, Karpenter events, availability and replacement times](docs/images/reclaim.gif)](docs/SpotGuard.pdf)

*Excerpt from the three-minute project demo, 00:30–01:20 at 4× speed.* [Read the 20 slides](docs/SpotGuard.pdf) · [Inspect the live terminal capture](docs/figures/s2/screenshots/05-r1-real-interruption-and-t6-scale-out-panes.png) · [Follow the event log](docs/analysis-s2.md)

## Results

Across five interruptions with advance warning, **2,911 of 2,911 probes succeeded**. When we terminated a worker without warning, the service briefly ran on three of six replicas and one probe failed.

| Interruption | Runs | Successful probes | Replacement ready after warning |
|:--|--:|--:|--:|
| Simulated notice via SQS | 3 | 1,759 / 1,759 | 33.1–41.2 s |
| AWS Fault Injection Service | 1 | 590 / 590 | 39.0 s |
| Unplanned EC2 reclaim | 1 | 562 / 562 | 42.7 s |
| Termination without warning | 1 | 585 / 586 | No warning |

Each run uses a fixed 300-second window at about two probes per second. The FIS clock above starts when the notice arrived, 25.3 seconds after the experiment began. Two sessions in one region are too small a sample to predict production availability.

[Compare all six runs (CSV)](docs/data/campaign/interruption-comparison.csv) · [Read the test protocols](docs/testing.md) · [Check the measurement windows](docs/RESULTS.md)

<details>
<summary><strong>Compare interruption timing and autoscaling</strong></summary>

![Time to detection, replacement and retirement across six runs](docs/figures/campaign/c2-milestones-all-interruptions.png)

Under CPU load, the Horizontal Pod Autoscaler requested 11 replicas. The configured capacity limits allowed nine to run, leaving two pending. The probe recorded 2,936 successful requests during the load test, including the real reclaim.

![Desired replicas, available capacity and pending pods during the load test](docs/figures/s2/a6-t6-autoscaling.png)

</details>

## Cost

In session two, Karpenter's price estimates put the two Spot workers **68.8% below** equivalent On-Demand capacity. Including the control plane, system node, storage and public IPv4 reduced the estimated saving to **31.1% for the whole cluster**.

[![Session two cost comparison for workers and the full cluster](docs/figures/s2/a4-cost-application-vs-cluster.png)](docs/analysis-s2.md)

| Compared with all On-Demand | Session 1 | Session 2 |
|:--|--:|--:|
| Application worker savings from live price estimates | 67.6% | 68.8% |
| Calculated cluster savings | 29.7% | 31.1% |
| AWS Cost Explorer charges before credits | $0.25 | $0.37 |

Cost Explorer showed **$0.62 before credits** across both days and **$0 net** after credits. These provisional, account-wide figures do not separate Spot from On-Demand. [See the billing reconciliation](docs/data/campaign/cost-reconciliation.csv) and [cost model](docs/cost-analysis.md).

## Architecture

[![EKS architecture with a dedicated On-Demand system node, Spot application workers, an On-Demand fallback pool and an EventBridge to SQS interruption path](docs/images/spotguard-architecture.png)](docs/images/spotguard-architecture.png)

1. **Detect the interruption.** EventBridge routes the EC2 warning to SQS. Karpenter taints the affected node to stop new pods landing there.
2. **Replace capacity.** Karpenter provisions a worker while draining the old one. The preferred Spot pool has a 4 vCPU limit. The On-Demand fallback pool adds up to 2 vCPUs.
3. **Keep serving.** A disruption budget limits voluntary evictions. Readiness checks and graceful shutdown let healthy replicas handle requests during the drain.
4. **Measure the impact.** A separate On-Demand node hosts the probe, Karpenter, Prometheus and Grafana so the application worker can disappear without taking the measurement tools with it.

[Explore the design decisions](docs/architecture.md) · [View the Grafana dashboard](docs/figures/s2/dashboard-overview.png) · [Inspect the NodePools](karpenter/)

## Quick start

### Try the app locally

Use Bash with Python 3.10+ and Make. No AWS account is required. See [workstation setup](docs/setup.md) for optional validation tools.

```bash
git clone https://github.com/Ridadata/spotguard-eks.git
cd spotguard-eks
make check
make app-run
```

Open [localhost:8080](http://localhost:8080) or run these checks in a second terminal. Press Ctrl+C in the first terminal to start graceful shutdown.

```bash
curl -fsS http://127.0.0.1:8080/readyz
curl -fsS http://127.0.0.1:8080/metrics
```

### Reproduce the AWS experiment

> [!WARNING]
> This lab creates billable AWS resources and deliberately interrupts instances. Use an isolated account, review the operator policies and confirm your identity and region before provisioning. Budget alerts do not cap spending.

Follow the [account setup](docs/setup.md) and [session runbook](docs/runbook.md). Run `make account-check` before deployment. End every session with `make cleanup` and verify the result with `make leftovers`. Both recorded sessions ended with zero project resources detected by that check.

### Deployment limits

The lab uses public subnets, one system node and broad operator permissions including `eks:*` and `fis:*`. Keep the demo service internal. Its unauthenticated `/burn` endpoint deliberately consumes CPU. Review [security guidance](SECURITY.md) before adapting the lab.

## Documentation

The [recorded data](docs/data/) and [figures](docs/figures/) accompany the December 2026 experiments. Public IPs in the node text exports use consistent documentation addresses from `192.0.2.0/24`. Historical planning documents describe the project at the time of each session.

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

ENSAH · Data Engineering · 2026/2027

| Member | GitHub | Main areas |
|---|---|---|
| Rida ADERKANE | [@Ridadata](https://github.com/Ridadata) | AWS account and IAM, safety guards, cleanup, Terraform, eksctl, Karpenter; tests T2–T4 |
| Mohamed Amine EL ABIDI | [@mohamedamineelabidi](https://github.com/mohamedamineelabidi) | Application, Kubernetes manifests, monitoring, CI, cost analysis; tests T1, T5, T6 |

Supervised by **Pr. H. ROUTAIB**, ENSAH, module *Cloud Computing, DataOps & MLOps*.

## Contributing

Branches `feat/…`, `fix/…`, `docs/…`; Conventional Commits; small pull requests reviewed by the other team
member; CI green before squash-merge. See **[CONTRIBUTING.md](CONTRIBUTING.md)**. AI-assisted work follows
**[CLAUDE.md](CLAUDE.md)**.
