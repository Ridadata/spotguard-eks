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
  <b><a href="#demo">Demo</a> · <a href="docs/SpotGuard.pdf">Presentation (PDF)</a> · <a href="#results">Results</a> · <a href="#architecture">Architecture</a> · <a href="#autoscaling">Scaling</a> · <a href="#observability">Grafana</a> · <a href="#cost">Cost</a> · <a href="#quick-start">Quick start</a> · <a href="#documentation">Docs</a></b>
</p>

# SpotGuard

SpotGuard runs a six-replica Kubernetes application on Amazon EC2 Spot. It uses **Karpenter** to replace interrupted workers and **Prometheus** to track what happens to traffic, capacity and cost.

**What happens if AWS takes back a worker just as demand rises?**

During our second EKS test session, EC2 reclaimed a worker 40 seconds into a load test. Karpenter launched a new Spot worker and added On-Demand capacity for the extra pods. **All 562 probe requests succeeded** in the five minutes after the warning.

| Availability with warning | Replacement time | Worker savings | Whole-cluster savings |
|:--:|:--:|:--:|:--:|
| **2,911 / 2,911** probes | **33.1–42.7 s** | **68.8%** | **31.1%** |
| Five interruption tests | Warning to Ready | Session 2 estimate | Session 2 estimate |

## Demo

[![Accelerated demo showing the interruption path, Karpenter events, availability and replacement times](docs/images/reclaim.gif)](docs/images/reclaim.gif)

*Excerpt from the three-minute project demo, 00:30–01:20 at 4× speed.* [Read the 20 slides](docs/SpotGuard.pdf) · [Inspect the live terminal capture](docs/figures/s2/screenshots/05-r1-real-interruption-and-t6-scale-out-panes.png) · [Follow the event log](docs/analysis-s2.md)

### A real interruption, second by second

On 6 December 2026 at 01:23:44 UTC, the EC2 Spot request recorded `instance-terminated-no-capacity`. The team had started a CPU load test 40 seconds earlier. No fault injection was running.

| After warning | What happened | Why it mattered |
|--:|:--|:--|
| **3.1 s** | Karpenter marked the affected node for removal. | New pods stopped landing on the departing worker. |
| **8.1 s** | A `c5.large` Spot replacement launched. | Replacement and graceful eviction ran in parallel. |
| **17.7 s** | A `c6a.large` On-Demand worker launched in another zone. | The Spot pool had reached its CPU limit as demand rose. |
| **42.7 s** | The replacement was Ready. | The cluster could schedule pods on the new Spot worker. |
| **59 s** | The last displaced pod was running. | It landed on the fallback worker. |
| **65 s** | Karpenter terminated the drained EC2 instance. | The instance stopped before the two-minute deadline. |
| **88.8 s** | Kubernetes removed the old node. | The node record disappeared 31.2 seconds before the deadline. |

[EC2 status evidence](docs/data/s2/raw/R1-ec2-evidence.txt) · [Event timeline](docs/data/s2/raw/R1-timeline.txt) · [Autoscaling events](docs/data/s2/autoscaling.csv)

## Results

Across five interruptions with advance warning, **2,911 of 2,911 probes succeeded**. When we terminated a worker without warning, the service briefly ran on three of six replicas and one probe failed.

| Interruption | Runs | Successful probes | Replacement ready after warning |
|:--|--:|--:|--:|
| Simulated notice via SQS | 3 | 1,759 / 1,759 | 33.1–41.2 s |
| AWS Fault Injection Service | 1 | 590 / 590 | 39.0 s |
| Unplanned EC2 reclaim | 1 | 562 / 562 | 42.7 s |
| Termination without warning | 1 | 585 / 586 | No warning |

[![Five warning windows. Replacement nodes became ready in 33.1 to 42.7 seconds. The old nodes were gone in 78.6 to 92.4 seconds.](docs/images/warning-window.svg)](docs/data/campaign/interruption-comparison.csv)

Each run uses a fixed 300-second window at about two probes per second. The FIS clock above starts when the notice arrived, 25.3 seconds after the experiment began. Two sessions in one region are too small a sample to predict production availability.

[Compare all six runs (CSV)](docs/data/campaign/interruption-comparison.csv) · [Read the test protocols](docs/testing.md) · [Check the measurement windows](docs/RESULTS.md)

## Architecture

[![EKS architecture with a dedicated On-Demand system node, Spot application workers, an On-Demand fallback pool and an EventBridge to SQS interruption path](docs/images/spotguard-architecture.png)](docs/images/spotguard-architecture.png)

1. **Detect the interruption.** EventBridge routes the EC2 warning to SQS. Karpenter taints the affected node to stop new pods landing there.
2. **Replace capacity.** Karpenter provisions a worker while draining the old one. The preferred Spot pool has a 4 vCPU limit. The On-Demand fallback pool adds up to 2 vCPUs.
3. **Keep serving.** A disruption budget limits voluntary evictions. Readiness checks and graceful shutdown let healthy replicas handle requests during the drain.
4. **Measure the impact.** A separate On-Demand node hosts the probe, Karpenter, Prometheus and Grafana so the application worker can disappear without taking the measurement tools with it.

[Explore the design decisions](docs/architecture.md) · [View the Grafana dashboard](docs/figures/s2/dashboard-overview.png) · [Inspect the NodePools](karpenter/)

### What runs where

| Layer | Configuration | Source |
|:--|:--|:--|
| Cluster | EKS 1.36 in `us-east-1`, two Availability Zones, public worker subnets | [eksctl manifest](cluster/cluster.yaml) |
| System | One On-Demand `t3.large` hosts the controller, probe and monitoring | [Cluster config](cluster/) |
| Workers | Karpenter 1.15.3 prefers Spot at weight 100 over On-Demand at weight 10 | [NodePool definitions](karpenter/nodepools.yaml) |
| Application | Six Python replicas, each requesting 500m CPU and 64 MiB of memory | [Deployment](k8s/20-deployment.yaml) · [Python server](app/app.py) |
| Image and experiments | Terraform manages ECR, the FIS experiment template and optional budgets | [Terraform](terraform/) · [FIS](terraform/fis.tf) |

<details>
<summary><strong>How a pod stops accepting requests during a drain</strong></summary>

The [disruption budget](k8s/40-pdb.yaml) allows one unavailable replica during voluntary evictions. The [deployment](k8s/20-deployment.yaml) gives Kubernetes a five-second pre-stop delay to update service endpoints. On SIGTERM the application reports HTTP 503 at `/readyz`, waits three seconds by default and shuts down. The pod has a 30-second termination grace period.

An abrupt instance termination can bypass that sequence. In the no-warning test, three replicas disappeared together. The probe recorded one failure while the cluster restored capacity.

[View the availability comparison](docs/figures/campaign/c1-availability-all-interruptions.png) · [Review the shutdown code](app/app.py)

</details>

## Autoscaling

The [Horizontal Pod Autoscaler](k8s/70-hpa.yaml) targets 60% CPU utilisation and can request 6–12 replicas. Karpenter decides whether another worker fits inside the configured CPU limits. During the load test these two controls reached different answers.

[![Six Spot replicas before load, six Spot plus three On-Demand replicas with two pending under load, then six Spot replicas after consolidation](docs/images/capacity.svg)](docs/data/s2/autoscaling.csv)

**The trade-off was visible at 01:26 UTC.** The autoscaler wanted 11 replicas. Nine were ready and two were waiting. The Spot and On-Demand pools had both reached their limits. The probe still succeeded 2,936 times in 2,936 attempts over the load test. Those requests include the real interruption window.

When load stopped, the autoscaler returned to six replicas. Karpenter consolidated the workers and removed the fallback node at 01:48 UTC.

<details>
<summary><strong>Inspect the full scaling trace and the separate fallback experiment</strong></summary>

![Replica demand, running nodes and pending pods during the complete T6 load test](docs/figures/s2/a6-t6-autoscaling.png)

In the separate T5 experiment, a temporary workload filled the available capacity. The fallback worker was Ready 40.6 seconds after the workload was added. Karpenter removed that worker 53.6 seconds after the workload was scaled down.

[Fallback events](docs/data/s2/fallback.csv) · [Load test summary](docs/data/s2/derived/t6-summary.csv)

</details>

## Observability

[![Session 2 Grafana panels showing worker counts, estimated prices, request rates and interruptions](docs/figures/s2/dashboard-overview.png)](docs/figures/s2/dashboard-overview.png)

The [probe](k8s/60-prober.yaml) requests the internal Kubernetes Service, waits half a second and repeats. A two-second timeout counts as a failure. The probe measures what a client inside the cluster sees. It cannot establish external availability or tail latency.

| Question | Where to look |
|:--|:--|
| Which capacity served traffic? | [Requests by capacity type](docs/figures/s2/dashboard/d08-requests-s-served-by-node-capacity-type.png) |
| Did available replicas dip? | [Available pods](docs/figures/s2/dashboard/d09-spot-demo-pods-available.png) |
| Did Karpenter receive the warning? | [Interruption messages](docs/figures/s2/dashboard/d10-interruption-messages-received-by-karpen.png) |
| How did the original dashboard look? | [Live Grafana capture](docs/figures/s2/screenshots/08-grafana-whole-session-2.png) · [Dashboard JSON](monitoring/dashboard-spot.json) |

<details>
<summary><strong>Explore the request counter in Prometheus</strong></summary>

This query groups successful requests to the application root by the capacity type of the serving node. The application counter measures responses that reached a pod. Use the independent probe log to count timeouts as well.

```promql
sum by (capacity_type) (
  rate(spotdemo_requests_total{path="/", code="200"}[1m])
)
```

[PodMonitor](k8s/50-podmonitor.yaml) · [Dashboard generator](monitoring/gen_dashboard.py) · [Prometheus exports](docs/data/s2/raw/)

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

<details>
<summary><strong>Where did the hourly savings come from?</strong></summary>

| Session 2 at 01:16:30 UTC | Spot workers | Equivalent On-Demand workers |
|:--|--:|--:|
| Application compute | $0.0530 | $0.1698 |
| EKS control plane | $0.1000 | $0.1000 |
| System worker | $0.0832 | $0.0832 |
| EBS and public IPv4 | $0.0227 | $0.0227 |
| **Calculated total per hour** | **$0.2589** | **$0.3757** |

The two workers saved an estimated $0.1168 per hour at this instant. The control plane and system node cost the same in both designs. [Download the breakdown](docs/data/s2/derived/cost-breakdown.csv).

![Calculated charges alongside AWS Cost Explorer figures](docs/figures/campaign/c3-cost-calculated-vs-aws-reported.png)

</details>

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

### Rebuild the results offline

The recorded probe logs, Prometheus exports and timelines are included. From the repository root, use a Python environment with Matplotlib to regenerate the analysis. This overwrites generated figures and derived tables in your checkout.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install matplotlib
make analyze PY=.venv/bin/python
```

Start with [the six-run comparison](docs/data/campaign/interruption-comparison.csv). The `window_*` columns use the same 300-second duration for every trial. The `reported_*` columns cover variable-length operator reports, which explains why some request counts differ.

### Reproduce the AWS experiment

> [!WARNING]
> This lab creates billable AWS resources and deliberately interrupts instances. Use an isolated account, review the operator policies and confirm your identity and region before provisioning. Budget alerts do not cap spending.

Follow the [account setup](docs/setup.md) and [session runbook](docs/runbook.md). Run `make account-check` before deployment. End every session with `make cleanup` and verify the result with `make leftovers`. Both recorded sessions ended with zero project resources detected by that check.

| Phase | What to verify | Reference |
|:--|:--|:--|
| Before provisioning | Account identity, region, quotas, budgets and existing resources | [Account checks](scripts/00-check-account.sh) |
| Provisioning | Terraform plan, EKS system node and Karpenter controller | [Runbook](docs/runbook.md) |
| T1 · Placement | Two Spot workers became Ready in 38 and 39 seconds in session two | [Provisioning data](docs/data/s2/provisioning.csv) |
| T2–T4 · Interruptions | Compare a simulated warning, FIS and abrupt loss | [Test procedures](docs/testing.md) |
| T5–T6 · Capacity | Observe On-Demand fallback, scaling and consolidation | [Session two analysis](docs/analysis-s2.md) |
| Teardown | Export evidence before cleanup. Use `make cleanup-all` at project end to include Terraform resources. | [Cleanup script](scripts/99-cleanup.sh) · [Leftover checks](scripts/check-leftovers.sh) |

### Deployment limits

The lab uses public subnets, one system node and broad operator permissions including `eks:*` and `fis:*`. Keep the demo service internal. Its unauthenticated `/burn` endpoint deliberately consumes CPU. Review [security guidance](SECURITY.md) before adapting the lab.

## Documentation

The [recorded data](docs/data/) and [figures](docs/figures/) accompany the December 2026 experiments. Public IPs in the node text exports use consistent documentation addresses from `192.0.2.0/24`. Historical planning documents describe the project at the time of each session.

<details>
<summary><strong>Browse the full project documentation</strong></summary>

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
| [docs/sessions.md](docs/sessions.md) | Historical session plans and recording checklist |
| [docs/cost-analysis.md](docs/cost-analysis.md) | Cost model, demonstration estimate, script, Grafana, Cost Explorer |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Symptoms, causes, fixes |
| [docs/deliverables.md](docs/deliverables.md) | Report outline, slides, video script, defense Q&A, final checklist |
| [docs/AUDIT_AND_PLAN.md](docs/AUDIT_AND_PLAN.md) | Historical (pre-AWS, 2026-11-30 to 12-04): audits, findings, readiness gates and the initial delivery plan |
| [docs/JOURNAL.md](docs/JOURNAL.md) | Session log (timestamps, costs, issues) |
| [docs/references.md](docs/references.md) | Sources |

</details>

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
