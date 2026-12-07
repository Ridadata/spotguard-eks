# Deliverables: report, slides, video

The project delivers three things: a **report**, a **presentation** and an **implementation video**. Write
the report in the language the module requires. The outline and starter texts below are in English.

## 1. Requirements and success criteria

From the module's project list (project 2, Cloud): *design and deploy a Kubernetes cluster on Amazon EC2
Spot Instances to host and orchestrate containerised applications while reducing cloud infrastructure
costs.* Expected outcome: *an operational Kubernetes cluster able to deploy and manage containerised
applications on Spot Instances, with interruption-tolerance mechanisms and a cost analysis.*

| Requirement | Implementation | Evidence (report / video) |
|---|---|---|
| Operational Kubernetes cluster | EKS 1.36 created with eksctl (+ CloudFormation for Karpenter) | `kubectl get nodes`, EKS console, CloudFormation stacks |
| On Spot Instances | Karpenter `spot` NodePool (variant: managed Spot node group) | label `karpenter.sh/capacity-type=spot`, EC2 console "Lifecycle: spot" |
| Deploy and manage containerised apps | Docker image → ECR → Deployment, Service, PDB, HPA | app web page, `kubectl get pods -o wide` |
| Interruption tolerance | EventBridge→SQS→Karpenter, diversification, On-Demand fallback, PDB, graceful shutdown, critical components on On-Demand | tests T2–T5 with availability measured by the probe |
| Cost analysis | Spot vs On-Demand script, Grafana dashboard, eks-node-viewer, Cost Explorer, projection | tables, charts, savings % |

| Required tool | Use |
|---|---|
| Docker | Application image (`app/Dockerfile`) |
| Kubernetes | Deployment, Service, PodDisruptionBudget, HPA, RBAC |
| AWS CLI | Administration, quotas, SQS, FIS, Spot prices, cleanup |
| eksctl | Cluster and system node group |
| Terraform | ECR, budgets with alerts, AWS FIS experiment template |
| Prometheus and Grafana | Cluster, Karpenter and app metrics; dashboards |
| GitHub | Code, team collaboration, GitHub Actions CI |

**Success criteria, with the evidence (all met):**

| # | Criterion | Result | Evidence |
|---|---|---|---|
| 1 | Application pods run 100 % on Spot in steady state | ✅ 2 Spot nodes, 6/6 pods, before and after every test | [RESULTS.md](RESULTS.md) T1; screenshots 01, 02 |
| 2 | A Spot interruption (simulated and real) causes **no failed request** (≥ 99.9 %) | ✅ **100 %** in 5/5 runs with a notice (T2 ×3, T3 FIS, R1 genuine AWS reclaim) | figures c1, c2; [analysis-s2.md](analysis-s2.md) §4–5 |
| 3 | On-Demand fallback and the return to Spot are automatic | ✅ T5 ×2, R1 + T6; consolidation back to Spot every time | figures a6, s2 dashboard; [analysis-s1.md](analysis-s1.md) §4 |
| 4 | Measured savings on application nodes exceed 50 % | ✅ **67.6 % / 68.8 %** (S1 / S2), 29.7–31.1 % for the whole small cluster | figures a0, a4, a5 |
| 5 | Reproducible (IaC + scripts) and fully deleted at the end | ✅ every session ended with `RESULT: nothing left. ✅` twice | screenshots 10–12; [JOURNAL.md](JOURNAL.md) |

## 2. Report

**Format:** 25–35 pages without appendices, 11–12 pt, numbered pages, numbered and captioned figures and
tables, cited sources. Code excerpts in the body stay short (10–15 lines max); the full code is in the
appendix or the GitHub repository (link on the title page).

### Outline

| Part | Pages | Content | Figures and tables |
|---|---|---|---|
| Title page | 1 | Université Abdelmalek Essaâdi — ENSAH, Data Engineering, module, title, team, supervisor Pr. H. ROUTAIB, 2026/2027, GitHub and video links | logos |
| Acknowledgements, abstracts, abbreviations, tables of contents | 3–4 | Starter texts below | list of figures and tables |
| **General introduction** | 1.5–2 | Context, problem statement, objectives, approach, outline | — |
| **Ch. 1 — Context and state of the art** | 7–9 | 1.1 Containers and Docker · 1.2 Kubernetes · 1.3 Amazon EKS · 1.4 EC2 pricing models · 1.5 Spot: pools, prices, interruptions, rebalance, allocation strategies, quotas · 1.6 Kubernetes + Spot approaches ([background.md](background.md)) | K8s architecture, pricing table, comparison table |
| **Ch. 2 — Analysis and design** | 5–6 | 2.1 Functional and non-functional requirements · 2.2 Target architecture · 2.3 Layered interruption tolerance · 2.4 Cost control (limits, budgets, cleanup) · 2.5 Constraints (account type, quotas) and sizing · 2.6 Justified technical choices ([architecture.md](architecture.md)) | architecture and sequence diagrams, decision and sizing tables |
| **Ch. 3 — Implementation** | 7–9 | 3.1 Environment and versions · 3.2 IaC: Terraform and eksctl/CloudFormation · 3.3 EKS cluster · 3.4 Karpenter · 3.5 Application · 3.6 Monitoring · 3.7 GitHub, CI and safety guards | console and terminal screenshots, commented YAML excerpts |
| **Ch. 4 — Tests, results and costs** | 6–8 | 4.1 Protocol and measurement tools · 4.2 Results T1–T6 and the real interruption R1 ([RESULTS.md](RESULTS.md), [analysis-s1.md](analysis-s1.md), [analysis-s2.md](analysis-s2.md)) · 4.3 Cost analysis ([cost-analysis.md](cost-analysis.md)) · 4.4 Discussion: limits, risks, recommendations | see the evidence map below |
| **Conclusion and perspectives** | 1–1.5 | Quantified results, lessons, limits, perspectives | — |
| References | 1 | [references.md](references.md), with access dates | — |
| Appendices | — | Main files, commands, logs | — |

**Abbreviations:** AMI, ASG, AZ, CI/CD, CNI, EBS, EC2, ECR, EKS, FIS, HPA, IaC, IAM, IMDS, MNG, NTH, OD, PDB, SCP, SQS, VPC.

### Starter texts (values filled from the measurements; keep the data class when you quote them)

**Abstract.** This project, carried out for the Cloud Computing, DataOps & MLOps course, configures a
Kubernetes cluster running on Amazon EC2 Spot Instances to reduce the cost of hosting containerised
applications. An Amazon EKS cluster was created with eksctl. Its application nodes are provisioned on demand
by Karpenter on diversified Spot capacity, with automatic fallback to On-Demand instances. Interruption
tolerance relies on interruption notices delivered through Amazon EventBridge and SQS, proactive node
draining, a PodDisruptionBudget and graceful application shutdown. Supporting infrastructure (ECR registry,
budget alerts, AWS FIS experiment) is defined with Terraform, monitoring uses Prometheus and Grafana, and the
code is versioned on GitHub with continuous integration. Five Spot interruptions with a two-minute notice
(three simulated, one injected with AWS FIS and one genuine reclaim by AWS) caused no failed request: the
measured availability was 100 %, and the replacement node was ready 33 to 43 seconds after the notice. Without
a notice, the same loss cost one failed request and half of the capacity for about a minute. The measured
saving on application nodes is 67.6–68.8 % compared with the same capacity On-Demand (about 30 % for the whole
small cluster, whose fixed costs dominate).
*Keywords: Kubernetes, Amazon EKS, EC2 Spot, Karpenter, fault tolerance, cost optimisation, Terraform, Prometheus.*

**General introduction (outline).**

1. The cloud made infrastructure elastic, but the bill became a major concern (FinOps).
2. Kubernetes became the standard for orchestrating containerised applications.
3. AWS sells its spare capacity as Spot Instances, up to 90 % cheaper, in exchange for the right to reclaim
   them with two minutes' notice.
4. **Problem statement:** *how can interruptible instances host containerised applications on Kubernetes
   reliably, while significantly reducing costs?*
5. Objectives: deploy an operational cluster, run the applications on Spot, implement and **test**
   interruption-tolerance mechanisms, **measure** the savings.
6. Approach: Infrastructure as Code, observability, chaos testing.
7. Outline of the report.

**Conclusion (outline).**

1. Restate the problem.
2. Quantified results: availability **100 %** during 5 interruptions with a notice (one of them real), replacement
   node Ready **33–43 s** after the notice, old node gone before the 120 s reclaim, savings **67.6–68.8 %** on
   application nodes (MEASURED), about 30 % on the whole cluster (CALCULATED), 57 % for 10 nodes (PROJECTION).
3. What the project taught the team: EKS, Karpenter, IaC, chaos engineering, FinOps.
4. Limits: account quotas, stateless application, public subnets, high fixed costs for a small cluster.
5. Perspectives:
   - private subnets and VPC endpoints;
   - Graviton (arm64) instances;
   - spot-to-spot consolidation;
   - Savings Plans for the stable base;
   - GitOps (Argo CD);
   - stateful workloads (EBS + replication);
   - EKS Auto Mode;
   - the whole cluster in Terraform.

### Screenshots and visual evidence

Screenshots are in [figures/s2/screenshots/](figures/s2/screenshots/) (numbered `01`–`12`, described in
[analysis-s2.md §2](analysis-s2.md)); generated figures in [figures/](figures/).

- [x] App web page with the SPOT badge: `02`
- [x] The 4 terminal panes during an interruption (nodes, probe, NodeClaims + HPA, Karpenter decisions): `01` (T1), `05`/`06` (R1, real)
- [x] Karpenter logs with `initiating delete from interruption message`: `05`/`06`
- [x] `kubectl get nodeclaims` (Spot + On-Demand fallback): `01`, `05`
- [x] Grafana dashboard after an interruption and over a whole session: `03`/`04`, `08`
- [x] eks-node-viewer with prices: `07`, `09`
- [x] `make cleanup` ending with "nothing left ✅" and empty consoles: `10`, `11`, `12`
- [x] Spot vs On-Demand price chart and the projection: figures [a0](figures/s1/a0-spot-vs-on-demand-prices.png), [a5](figures/s1/a5-projection-10-nodes.png)
- [x] Availability report: text in [data/s2/raw/prober-20261206-011438.log](data/s2/raw/prober-20261206-011438.log) (quote the last lines)
- [ ] **No cluster needed:** green CI run on GitHub (Actions tab), `make help`, `make account-check` (the ID is masked)
- [ ] **No cluster needed:** console budgets, ECR repository with its image, FIS experiment template (hide the top bar)
- [x] Cost Explorer by *Service*, daily, 2026-12-05/06: `13`, `14` in [figures/campaign/screenshots/](figures/campaign/screenshots/) (account-level, not tag-filtered)
- [ ] Optional: Cost Explorer by *Purchase option*, or filtered on `project = spotguard`
- [ ] Optional, needs a cluster (Session 3 only): CloudFormation stacks while creating, EC2 *Instance lifecycle = spot*, Karpenter Capacity dashboard

### Evidence map (what goes where)

| Report section / slide | Figure or screenshot | Class |
|---|---|---|
| Ch. 1.5 Spot prices · slide 4 | [a0](figures/s1/a0-spot-vs-on-demand-prices.png) Spot vs On-Demand per type | MEASURED |
| Ch. 2.2 Architecture · slide 5 | [architecture diagram](images/spotguard-architecture.png) | — |
| Ch. 3.4–3.5 Karpenter, app · slides 6, 8 | screenshots `01`, `02` | MEASURED |
| Ch. 4.2 Interruptions · slides 9–10 | [c2](figures/campaign/c2-milestones-all-interruptions.png) milestones, [c1](figures/campaign/c1-availability-all-interruptions.png) availability, [a3 S1](figures/s1/a3-traffic-around-interruptions.png) / [a3 S2](figures/s2/a3-traffic-around-interruptions.png) traffic per node, screenshot `05` (real interruption live) | MEASURED / CALCULATED |
| Ch. 4.2 Fallback and autoscaling · slide 10 | [a6](figures/s2/a6-t6-autoscaling.png) T6, [S2 dashboard](figures/s2/dashboard-overview.png), screenshot `08` | MEASURED |
| Ch. 4.3 Costs · slide 11 | [a4 S1](figures/s1/a4-cost-application-vs-cluster.png) / [a4 S2](figures/s2/a4-cost-application-vs-cluster.png), [a5](figures/s1/a5-projection-10-nodes.png) projection, screenshot `07` (prices per node) | MEASURED / CALCULATED / PROJECTION |
| Ch. 4.3 Real cost · slide 11 | [c3](figures/campaign/c3-cost-calculated-vs-aws-reported.png) calculated vs AWS-reported, Cost Explorer screenshots [`13`](figures/campaign/screenshots/13-cost-explorer-overview.png), [`14`](figures/campaign/screenshots/14-cost-explorer-breakdown-by-service.png) | CALCULATED vs MEASURED (AWS-reported, provisional) |
| Ch. 3.7 Safety, cleanup · slide 13 | screenshots `10`–`12` | MEASURED |
| Appendix: raw data | [data/](data/) (`raw/exports/` masked) | MEASURED |

## 3. Presentation (slide by slide)

**Target: 12–15 minutes** plus questions; each member presents about half. One idea per slide, large
screenshots, big numbers, no walls of code (10 lines max). Consistent colour code, as in the report figures: **blue = Spot**,
**orange = On-Demand**.

| # | Title | Content | Visual | Who | Time |
|---|---|---|---|---|---|
| 1 | Title | Subject, team, supervisor, ENSAH 2026/2027 | logos | Rida | 0:20 |
| 2 | Context and problem | Cloud cost, Spot principle (up to −90 %), 2-min interruption risk, the question | simple diagram | Rida | 1:00 |
| 3 | Objectives and deliverables | 4 objectives, required tools | tool icons | Amine | 0:40 |
| 4 | Spot in one slide | Pools (type × zone), notice, rebalance, allocation strategies, quotas | pool diagram | Rida | 1:10 |
| 5 | Architecture | Overview diagram, explained bottom-up | diagram | Rida | 1:20 |
| 6 | Why Karpenter? | MNG / NTH / Karpenter comparison; spot and fallback NodePools | reduced table | Amine | 1:00 |
| 7 | Infrastructure as Code | Terraform (ECR, budgets, FIS), eksctl + CloudFormation, scripts, safety guards | repo tree | Rida | 0:50 |
| 8 | The app and its resilience | Docker → ECR, 6 replicas, PDB, preStop, readiness, RBAC | YAML excerpt (10 lines) | Amine | 1:00 |
| 9 | Handling an interruption | Sequence diagram | diagram | Rida | 1:10 |
| 10 | Test results | 6 interruption runs: 0 failed requests with a notice, 1 without; Ready 33–43 s after the notice; **a real AWS reclaim handled live**; T6 guardrail | figure c2 (or c1) + screenshot `05` + figure a6 | Amine | 1:30 |
| 11 | Cost analysis | Spot vs On-Demand per type, −68 % on nodes vs −30 % for the whole small cluster, 10-node projection | figures a0, a4, a5 + 3 key figures | Amine | 1:20 |
| 12 | Demo (optional) | 60–90 s: screenshots `05` → `08` → `10`, or a clip if one was recorded | screenshots / video | Amine | 1:30 |
| 13 | Difficulties and solutions | Real issues from the journal: account type and quotas, Docker credential store vs ECR token, `aws login` with Go-SDK tools, budgets counting credits, a transient Helm/API failure, the prediction "fallback on interruption" corrected by the measurements | 2-column table | both | 0:50 |
| 14 | Conclusion and perspectives | Quantified results, limits, 3 perspectives | — | Rida | 0:50 |
| 15 | Thank you, questions | GitHub and video links | QR codes | — | — |

**Tips:**

- Rehearse **twice** with a timer.
- Master the defense answers below.
- Keep a PDF backup.
- Do **not** create a cluster live: show the video.

## 4. Implementation video (timed script)

**Goal:** an **8–10 minute** video, narrated by both members, that **proves** everything works. The best
moment is the interruption, with the probe staying at 100 %.

**Technical preparation (simple tools, no editing software needed)**

- **Without a new AWS session (recommended):** build the video from the slides. Put the screenshots and figures
  on the slides in the order of the table below, then use PowerPoint *Record → Export to video* (MP4) and narrate
  slide by slide. The real interruption (screenshot `05`) is the key moment.
- **Screen recordings,** if any: Windows Snipping Tool (*Record*), 1920×1080. Insert the clips into the slides,
  or join them with Clipchamp (built into Windows) if needed.
- **Never show** access keys, `~/.aws`, the Grafana password or the **account ID** (AWS console top bar, `sts`
  output, ECR URLs). `env.sh` masks the ID in the terminal.
- **Publishing:** unlisted YouTube or Google Drive, with the link in the report.

| Time | Sequence | On screen | Narration (idea) |
|---|---|---|---|
| 0:00–0:30 | Introduction | Title slide, then architecture | Subject, goal, team |
| 0:30–1:15 | The repository | GitHub: tree, green CI, `make help` | "Everything is code, reproducible and checked" |
| 1:15–2:15 | Terraform and cluster | `make tf-apply`, then `make cluster` (sped up), `kubectl get nodes` | Roles of Terraform, eksctl and the Karpenter stack |
| 2:15–3:00 | Monitoring and Karpenter | `make monitoring`, `make karpenter`, `kubectl get nodepools`, `nodepools.yaml` excerpt | Spot NodePool first, On-Demand fallback, limits |
| 3:00–4:15 | App on Spot (T1) | screenshots `01`, `02` (or a recording of `make deploy`) | Provisioning in under a minute, Spot nodes, prices |
| 4:15–6:30 | **Interruption** | figure c2, then screenshot `05`: the **real** AWS reclaim handled live; figure a3 | Notice, taint, new node, evictions one by one, 0 errors |
| 6:30–7:15 | Fallback, autoscaling and return (T5, T6) | figure a6, screenshot `08` | Automatic fallback, limits as a cost guardrail, back to Spot |
| 7:15–8:15 | Costs | figures a0, a4, a5, screenshot `07` | Key figures |
| 8:15–9:00 | Cleanup | screenshots `09`–`12` | Rigour, no leftover cost |
| 9:00–9:30 | Conclusion | Closing slide | Results and perspectives |

> A recording session (S3) is optional: only if a sequence above has no usable visual
> ([sessions.md](sessions.md)).

## 5. Team organisation

| Area | Rida ADERKANE | Mohamed Amine EL ABIDI |
|---|---|---|
| Account, quotas, budgets, safety guards | ✔ owner | reviews |
| Terraform (ECR, budgets, FIS) | ✔ | reviews |
| eksctl, CloudFormation, Karpenter, NodePools, cleanup | ✔ | reviews |
| Python app, Dockerfile, ECR, manifests, unit tests | reviews | ✔ |
| Prometheus, Grafana, dashboard | reviews | ✔ |
| GitHub Actions CI | reviews | ✔ |
| Tests (run + measurements) | ✔ T2, T3, T4 | ✔ T1, T5, T6 |
| Cost analysis (script, Cost Explorer) | reviews | ✔ |
| Report | Ch. 1.3–1.6, 3.1–3.4, 4.1–4.2 | Ch. 1.1–1.2, 3.5–3.7, 4.3 |
| Written together | Introduction, Ch. 2, 4.4, conclusion | Introduction, Ch. 2, 4.4, conclusion |
| Slides and video | slides 1, 2, 4, 5, 7, 9, 14; narration infra + tests | slides 3, 6, 8, 10–12; narration app + costs; editing |

**Work plan (as run):**

| Step | Content | AWS? | Status |
|---|---|---|---|
| S0 (2026-12-04) | Tools in WSL, profiles, `make account-check`, `make tf-apply` (ECR, FIS template; budgets stay in the console), `make costs` | read-only + no cluster | ✅ |
| S1 (2026-12-05) | Image, cluster, monitoring, Karpenter, T1–T5 (incl. T3 FIS), exports, cleanup | yes (1 h 23 min) | ✅ |
| S2 (2026-12-06) | T1 run 2, T2 run 3, T5 replay, T6 (+ real interruption R1), screenshots, cleanup | yes (1 h 44 min) | ✅ |
| — | Report writing (each member's chapters), slides, video from the slides, two rehearsals | no | ⏳ |
| S3 (optional) | Recording session, only if a visual is missing | yes (~1 h) | – |
| Billing (2026-12-07) | Cost Explorer read and exported (daily, by service), reconciled with the calculation | console, read-only | ✅ |
| Final | After the defense: `make cleanup-all`, final `make leftovers`; the December invoice confirms the provisional figures | no cluster | ⏳ |

## 6. Likely defense questions

1. **What is a Spot Instance, and why is it cheaper?** Spare EC2 capacity sold at a large discount (up to
   90 %). AWS can reclaim it with a 2-minute notice.
2. **What exactly happens during an interruption?**
   - EC2 emits the notice, and EventBridge forwards it to SQS.
   - Karpenter reads it, marks the pool unavailable, makes the node unschedulable and launches a replacement.
   - It drains the node while respecting the PDB.
   - The pods stop cleanly (preStop, readiness 503, SIGTERM).
   - EC2 reclaims the instance.
3. **Rebalance recommendation vs interruption notice?** The recommendation signals an **elevated risk**,
   sometimes earlier. The notice announces a **certain** reclaim in 2 minutes. Karpenter acts only on the
   notice; for the recommendation it only emits an event.
4. **Why Karpenter rather than Cluster Autoscaler with Spot groups?**
   - No fixed groups: it chooses among dozens of types.
   - It is faster.
   - It handles interruptions natively and falls back to On-Demand.
   - Consolidation lowers cost.
5. **How does the application stay available?**
   - 6 replicas on at least 2 nodes, with a PDB.
   - Early drain and parallel replacement.
   - Graceful shutdown.
   - Readiness and liveness probes.
   - Availability measured by the probe: **100 %** in all 5 interruptions with a notice (2 936 requests during T6, 0 failed).
6. **What are the PodDisruptionBudget and `preStop` for?** The **PDB** limits evictions to one pod at a
   time. **`preStop`** gives the Service 5 seconds to drop the pod before SIGTERM, so no request is lost.
7. **Why diversify instance types and zones?** Each pool (type × zone) has its own capacity. More pools mean
   less risk of interruption or unavailability, and more choice for `price-capacity-optimized`.
8. **What if there is no Spot capacity at all?** Karpenter caches the offering as unavailable for 3 minutes
   and falls back to the On-Demand NodePool. T5 demonstrates the same fallback through the Spot limit.
9. **Which workloads should not run on Spot?** Single-instance databases, long non-restartable jobs, critical
   controllers like Karpenter or monitoring. Here they run on the On-Demand node.
10. **Does Spot reduce the EKS control plane cost?** No, it stays at $0.10/h. The saving applies to compute nodes.
11. **How much did the project cost, and what saving did you measure?** AWS reports **$0.62** for the two
    test days before credits ($0.25 + $0.37), all covered by the promotional credits: **$0 net**. These are
    account-level, rounded and provisional Cost Explorer figures. We had calculated $0.74; the $0.12 difference
    is on Session 1, mostly a FIS charge we expected but that does not appear in the bill.
    Saving **67.6–68.8 %** on application nodes (MEASURED), about 30 % for the whole 3-node cluster
    (CALCULATED). 10 nodes: $779 → $331 per month, −57.5 % (PROJECTION, 2026-12-04 prices).
12. **Why public subnets? Is it safe?**
    - It is a cost choice: no NAT gateway.
    - The security groups allow only cluster traffic, there is no SSH, and IMDSv2 is enforced.
    - Production would use private subnets with a NAT gateway or VPC endpoints.
13. **How did you simulate an interruption, and how does it differ from FIS?** With SQS we inject the message
    EventBridge would produce: Karpenter follows the same path, but Karpenter terminates the instance. With
    FIS, EC2 really interrupts the instance: an end-to-end test, billed per action-minute.
14. **Why Terraform and eksctl together?** eksctl is the official EKS cluster lifecycle tool. Terraform
    manages cluster-independent resources (ECR, budgets, FIS) that survive the cluster deletion at each session.
15. **What is consolidation?** Karpenter removes empty nodes and replaces a node with a cheaper one when its
    pods fit. That is why the On-Demand fallback node goes back to Spot.
16. **What is `price-capacity-optimized`?** A Spot allocation strategy that picks pools that are both the
    cheapest and the least likely to be interrupted.
17. **How would you scale this to production?**
    - Higher quotas and 3 zones.
    - Graviton instances.
    - Savings Plans for the stable base.
    - Private subnets.
    - GitOps.
    - Prometheus alerts.
    - Several NodePools per workload type.
18. **Why is the system node On-Demand?** It hosts what handles and measures interruptions (Karpenter,
    Prometheus, the probe); those components must not be interrupted themselves.
19. **How did you keep a personal AWS account safe and the bill at zero?**
    - Temporary credentials only (`aws login`, MFA), an IAM user scoped to the project's names, explicit
      denies on purchases and on every region but `us-east-1`; no access keys exist.
    - Identity guards: profile, account ID, never root, kubectl context.
    - Budgets measured before credits, so they alert while the credits pay.
    - NodePool limits under the quotas.
    - Tags on every resource.
    - A cleanup verified by a read-only leftover check after every session.

20. **Did you ever see a real interruption?** Yes. During T6, AWS reclaimed one of our Spot instances
    (`instance-terminated-no-capacity`). Karpenter got the notice 3 s later, the replacement was Ready at +43 s,
    the old node was gone at +89 s (before the 120 s reclaim), and **no request failed**
    ([analysis-s2.md §5](analysis-s2.md)).
21. **Why was the replacement Spot and not On-Demand, although the Spot NodePool was full?** Karpenter does not
    count a node that is being deleted against the NodePool limit, so the interrupted node's 2 vCPU were free
    again for its replacement ([analysis-s1.md §4](analysis-s1.md), with the source code lines).
22. **Why did the HPA stop at 11 and not 12?** For scale-up, the HPA counts Pending pods (no metrics) as 0 %
    CPU: (9 × 67 % + 2 × 0 %) / 11 ≈ 55 % < 60 % target. Meanwhile the NodePool limits refused more nodes:
    that is the cost guardrail working.
23. **How reliable are your numbers?** Small samples (n = 3 for T2, 1 for T3, T4, R1), one region, `.large`
    nodes, about 2 requests/s. Every number is labelled MEASURED, CALCULATED or PROJECTION, and the raw data
    is in the repository.
24. **Why is the AWS bill lower than your calculation?** Session 1: $0.25 billed vs $0.37 calculated.
    - **−$0.10:** no FIS line appears in the bill. We do not know why yet; the December invoice will tell.
    - **−$0.017:** AWS bills the EKS control plane for its life (1.13 h), while we counted from the start of
      `eksctl create` (1.31 h). The eksctl logs show this in both sessions.
    - **The rest:** rounding.

    Session 2 matched: $0.37 vs $0.37. We kept both numbers, labelled separately
    ([analysis-s2.md §11](analysis-s2.md#11-calculated-vs-aws-reported-cost-campaign)).

## 7. Final delivery checklist

**Technical**

- [x] Clean GitHub repository: README, no secret, CI green (solo mode since 2026-12-05: self-merge after green CI)
- [x] Tests T1–T6 done (+ the real interruption R1); [RESULTS.md](RESULTS.md) filled; data, masked logs and screenshots in [docs/data/](data/) and [docs/figures/](figures/)
- [x] Every session cleaned up and verified twice (`RESULT: nothing left. ✅`)
- [x] Cost Explorer: AWS-reported cost of S1 and S2 in [RESULTS.md](RESULTS.md) ($0.25 + $0.37 = $0.62 before credits, $0 net; provisional)
- [ ] December invoice: confirm the provisional figures (and whether FIS was charged)
- [ ] After the defense: `make cleanup-all`, `./scripts/check-leftovers.sh --all` green, consoles checked empty, console budgets kept (alerts after the project), Terraform budgets destroyed

**Report**

- [ ] Complete title page (GitHub and video links)
- [ ] Abstracts, tables of contents, abbreviations
- [ ] The 4 chapters, conclusion, references
- [ ] Figures numbered and cited in the text
- [ ] Every number matches [RESULTS.md](RESULTS.md) and carries its data class (MEASURED / CALCULATED / PROJECTION)
- [ ] Proofread by the other member; exported to PDF

**Presentation**

- [ ] 14–15 slides, 12–15 minutes
- [ ] Two rehearsals done
- [ ] PDF backup ready
- [ ] Both members master the defense answers

**Video**

- [ ] 8–10 minutes, clear sound, no secret or account ID visible
- [ ] An interruption shown (screenshot `05`, the real one, or a T2 recording), probe at 100 %
- [ ] Costs and cleanup shown
- [ ] Link tested from another account
