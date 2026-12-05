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

**Success criteria we can claim:**

1. Application pods run 100 % on Spot in steady state.
2. A Spot interruption (simulated and real) causes **no failed request** (measured availability ≥ 99.9 %).
3. On-Demand fallback and the return to Spot are automatic.
4. Measured savings on application nodes exceed 50 %.
5. Everything is reproducible (IaC + scripts) and fully deleted at the end.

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
| **Ch. 4 — Tests, results and costs** | 6–8 | 4.1 Protocol and measurement tools · 4.2 Results T1–T5 ([RESULTS.md](RESULTS.md)) and analysis · 4.3 Cost analysis ([cost-analysis.md](cost-analysis.md)) · 4.4 Discussion: limits, risks, recommendations | timelines, Grafana panels, Spot vs On-Demand chart, projection |
| **Conclusion and perspectives** | 1–1.5 | Quantified results, lessons, limits, perspectives | — |
| References | 1 | [references.md](references.md), with access dates | — |
| Appendices | — | Main files, commands, logs | — |

**Abbreviations:** AMI, ASG, AZ, CI/CD, CNI, EBS, EC2, ECR, EKS, FIS, HPA, IaC, IAM, IMDS, MNG, NTH, OD, PDB, SCP, SQS, VPC.

### Starter texts (replace the [brackets] with measured values)

**Abstract.** This project, carried out for the Cloud Computing, DataOps & MLOps course, configures a
Kubernetes cluster running on Amazon EC2 Spot Instances to reduce the cost of hosting containerised
applications. An Amazon EKS cluster was created with eksctl. Its application nodes are provisioned on demand
by Karpenter on diversified Spot capacity, with automatic fallback to On-Demand instances. Interruption
tolerance relies on interruption notices delivered through Amazon EventBridge and SQS, proactive node
draining, a PodDisruptionBudget and graceful application shutdown. Supporting infrastructure (ECR registry,
budget alerts, AWS FIS experiment) is defined with Terraform, monitoring uses Prometheus and Grafana, and the
code is versioned on GitHub with continuous integration. Simulated and real interruptions kept availability
at [X] %, and the cost analysis shows [Y] % savings on application nodes compared with an all On-Demand setup.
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
2. Quantified results: availability [X] % during interruptions, node replaced in [Z] s, savings [Y] % on nodes.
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

### Screenshots to take (tick as you go)

- [ ] `00-check-account.sh`: quotas and Spot allowed (blur the account ID)
- [ ] `terraform apply` and the budget in the console
- [ ] CloudFormation stacks and the EKS cluster overview
- [ ] `kubectl get nodes` before and after Karpenter
- [ ] `kubectl get nodepools,ec2nodeclasses`
- [ ] `kubectl get nodeclaims -o wide` (Spot)
- [ ] EC2 console, *Instance lifecycle* = spot
- [ ] App web page (SPOT badge)
- [ ] The 4 tmux panes during T2 and T3
- [ ] Karpenter logs with `initiating delete from interruption message`
- [ ] Availability report
- [ ] Grafana dashboard before, during and after an interruption
- [ ] Karpenter Capacity dashboard
- [ ] eks-node-viewer with prices
- [ ] `spot_vs_ondemand.png` and the projection
- [ ] Cost Explorer by *Purchase option*
- [ ] Green CI run on GitHub
- [ ] `make cleanup` ending with "nothing left ✅" and empty consoles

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
| 10 | Test results | T1–T5 table (delays, availability), Grafana panel during T2 | table + chart | Amine | 1:30 |
| 11 | Cost analysis | Spot vs On-Demand chart, live hourly cost, 10-node projection | chart + 3 key figures | Amine | 1:20 |
| 12 | Demo (optional) | 60–90 s clip of T2, sped up | video | Amine | 1:30 |
| 13 | Difficulties and solutions | Real issues from the journal (quotas, no NAT, arm64 image, budget alerts with credits, aws login with Go-SDK tools, personal account safety) | 2-column table | both | 0:50 |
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

**Technical preparation**

- **Recording:** **OBS Studio** at 1920×1080, 30 fps, MP4 (H.264). Use a headset microphone in a quiet room.
- **Terminal:**
  - 16–18 pt font, dark background, short prompt (`export PS1='$ '`), tmux with 4 panes ([runbook.md](runbook.md)).
  - **Never show** access keys, `~/.aws`, the Grafana password or the **account ID**. `env.sh` masks the ID;
    blur ECR URLs and `sts` output while editing.
- **Editing:**
  - Record **in sequences** and speed up the waits (cluster creation ×10 or ×20), with an on-screen
    "sped up ×10" caption.
  - Edit with Shotcut, DaVinci Resolve or Clipchamp; add a title and a closing slide.
- **Publishing:** unlisted YouTube or Google Drive, with the link in the report.

| Time | Sequence | On screen | Narration (idea) |
|---|---|---|---|
| 0:00–0:30 | Introduction | Title slide, then architecture | Subject, goal, team |
| 0:30–1:15 | The repository | GitHub: tree, green CI, `make help` | "Everything is code, reproducible and checked" |
| 1:15–2:15 | Terraform and cluster | `make tf-apply`, then `make cluster` (sped up), `kubectl get nodes` | Roles of Terraform, eksctl and the Karpenter stack |
| 2:15–3:00 | Monitoring and Karpenter | `make monitoring`, `make karpenter`, `kubectl get nodepools`, `nodepools.yaml` excerpt | Spot NodePool first, On-Demand fallback, limits |
| 3:00–4:15 | App on Spot (T1) | `make image`, `make deploy`, Pending pods then Spot nodes (eks-node-viewer), "SPOT" page | Provisioning in a minute, prices shown |
| 4:15–6:30 | **Interruption (T2 or T3)** | 4 tmux panes, then `make report SINCE=<t0>` | Notice, cordon, new node, evictions, 0 errors |
| 6:30–7:15 | Fallback and return (T5) | inflate 1 then 0, `on-demand` NodeClaim, consolidation | Automatic fallback and cost control |
| 7:15–8:15 | Costs | Grafana savings %, `make costs` output, chart | Key figures |
| 8:15–9:00 | Cleanup | `make cleanup` (sped up), "nothing left ✅", empty console | Rigour, no leftover cost |
| 9:00–9:30 | Conclusion | Closing slide | Results and perspectives |

> Dedicate **one session to recording**: create the cluster, record sequences 3:00–8:15 in one go, then
> clean up. Keep T2 (repeatable at will) as the safe option and T3 (FIS) as a bonus.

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

**Work plan (sessions in order; no AWS cost before S1):**

| Step | Content | AWS? |
|---|---|---|
| P0 | Tools in WSL, profile `ensah`, read-only `00-check-account.sh`, quotas, `make check` green | read-only |
| S1 | `make tf-plan` + `make tf-apply` (ECR, FIS template; budgets stay in the console); activate the `project` tag (root) | yes, no cluster |
| S2 | Phases 2–5 + T1, screenshots, tag `v0.1.0`, cleanup | yes (~3 h) |
| S3 | T2 ×3, T4, T5, Grafana captures, cleanup | yes (~3 h) |
| S4 | T3 (FIS), T6, `make costs`, eks-node-viewer, cleanup | yes (~3 h) |
| — | Report writing (each member's chapters) and cross-review | no |
| — | Slides and two rehearsals | no |
| S5 | **Recording session** for the video, then cleanup | yes (~3 h) |
| S6 | ≥ 24 h after S5: Cost Explorer captures, `make cleanup-all`, final `make leftovers` | yes, no cluster |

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
   - Availability measured by the probe: [X] %.
6. **What are the PodDisruptionBudget and `preStop` for?** The **PDB** limits evictions to one pod at a
   time. **`preStop`** gives the Service 5 seconds to drop the pod before SIGTERM, so no request is lost.
7. **Why diversify instance types and zones?** Each pool (type × zone) has its own capacity. More pools mean
   less risk of interruption or unavailability, and more choice for `price-capacity-optimized`.
8. **What if there is no Spot capacity at all?** Karpenter caches the offering as unavailable for 3 minutes
   and falls back to the On-Demand NodePool. T5 demonstrates the same fallback through the Spot limit.
9. **Which workloads should not run on Spot?** Single-instance databases, long non-restartable jobs, critical
   controllers like Karpenter or monitoring. Here they run on the On-Demand node.
10. **Does Spot reduce the EKS control plane cost?** No, it stays at $0.10/h. The saving applies to compute nodes.
11. **How much did the project cost, and what saving did you measure?** Real cost [Cost Explorer]. Saving
    [Y] % on application nodes. 10-node projection: [script output].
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

## 7. Final delivery checklist

**Technical**

- [ ] Clean GitHub repository: README, no secret, CI green, commits and reviews from both members
- [ ] Tests T1–T5 done; [RESULTS.md](RESULTS.md) filled; logs in `results/` (not in Git, copied into the report)
- [ ] `make cleanup-all` run, `./scripts/check-leftovers.sh --all` green, consoles checked empty, console budgets kept (alerts after the project), Terraform budgets destroyed

**Report**

- [ ] Complete title page (GitHub and video links)
- [ ] Abstracts, tables of contents, abbreviations
- [ ] The 4 chapters, conclusion, references
- [ ] Figures numbered and cited in the text
- [ ] Real numbers instead of every [X], [Y], [Z]
- [ ] Proofread by the other member; exported to PDF

**Presentation**

- [ ] 14–15 slides, 12–15 minutes
- [ ] Two rehearsals done
- [ ] PDF backup ready
- [ ] Both members master the defense answers

**Video**

- [ ] 8–10 minutes, clear sound, no secret or account ID visible
- [ ] T2 (or T3) shown in full, probe at 100 %
- [ ] Costs and cleanup shown
- [ ] Link tested from another account
