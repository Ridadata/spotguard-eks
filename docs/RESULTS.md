# Results

Times in UTC, as printed by the probe and Karpenter. Never invent a value: leave a cell empty until measured.
Account IDs and ARNs must not appear here. Comparison, figures and data classes: [analysis-s1.md](analysis-s1.md)
(Session 1) and [analysis-s2.md](analysis-s2.md) (Session 2 and the campaign comparison).

## Environment

| Item | Value |
|---|---|
| Date(s) of the measurements | 2026-12-05 (Session 1, cluster created 11:25:55, tests 11:51–12:27 UTC); 2026-12-06 (Session 2, cluster created 00:32:28, tests 01:04–01:49 UTC) |
| Region and zones | us-east-1; eksctl VPC in us-east-1a / us-east-1f (Session 1) and us-east-1c / us-east-1f (Session 2); nodes in the public subnets |
| EKS / Karpenter / kube-prometheus-stack | 1.36 (v1.36.5-eks) / 1.15.3 / 94.3.0; AMI `al2023@v20261119` |
| Account vCPU quotas (On-Demand / Spot) | 5 / 5 (Session 1); 16 / 32 (read on 2026-12-06 at 02:21 UTC). The NodePool limits stayed at 4 / 2, so the quotas did not constrain the Session 2 tests |
| NodePool limits (spot / on-demand) | 4 / 2 |

## T1 — Provisioning

`make deploy` started at 11:51:13; the rollout of the 6 pods completed at 11:52:24 (71 s).

| NodeClaim | Type | Capacity | Zone | Price ($/h) | Created | Ready | Delay (s) |
|---|---|---|---|---|---|---|---|
| spot-gc78x | c7i.large | spot | us-east-1a | 0.0255 | 11:51:32 | 11:52:04 | 32 |
| spot-hbklr | c5a.large | spot | us-east-1f | 0.0253 | 11:51:32 | 11:52:09 | 37 |

Prices: `describe-spot-price-history` for that type and zone at 11:53. Each node ran 3 `spot-demo` pods.

**Run 2 (Session 2):** `make deploy` started at 01:04:00; the rollout completed at 01:05:11 (71 s).

| NodeClaim | Type | Capacity | Zone | Price ($/h) | Created | Ready | Delay (s) |
|---|---|---|---|---|---|---|---|
| spot-g8d5m | c5.large | spot | us-east-1c | | 01:04:18 | 01:04:57 | 39 |
| spot-pgl22 | c5a.large | spot | us-east-1f | | 01:04:18 | 01:04:56 | 38 |

Spot prices were not queried in Session 2; the dashboard's price estimate for both nodes is in the Costs table.

## T2, T3, T4 — Interruptions

t1 is the time Karpenter received the message and **tainted** the node (Karpenter taints with
`karpenter.sh/disrupted:NoSchedule`; it does not cordon, so `SchedulingDisabled` never appears). Delays in
parentheses are counted from t0. Requests are counted from t0 to the availability report at the end of the
observation window (steady state, then 3 minutes without NodeClaim changes).

| Test / run | Target node (type, zone) | t0 trigger | t1 taint | t2 new node Ready | t3 pods Running | t4 old node gone | Replacement (type, capacity) | Requests | Failures | Availability |
|---|---|---|---|---|---|---|---|---|---|---|
| T2 run 1 (SQS) | c5a.large, us-east-1f | 11:54:38 | 11:54:40.7 (+2 s) | 11:55:19 (+41 s) | 11:55:37 (+59 s) | 11:56:05 (+87 s) | c6a.large, spot | 662 | 0 | 100.00 % |
| T2 run 2 (SQS) | c6a.large, us-east-1f | 12:01:48 | 12:01:50.1 (+2 s) | 12:02:29 (+41 s) | 12:02:47 (+59 s) | 12:03:20 (+92 s) | c5a.large, spot | 667 | 0 | 100.00 % |
| T2 run 3 (SQS, S2) | c5a.large, us-east-1f | 01:09:19 | 01:09:20.8 (+2 s) | 01:09:52 (+33 s) | 01:10:07 (+48 s) | 01:10:38 (+79 s) | c7i-flex.large, spot | 625 | 0 | 100.00 % |
| T3 (AWS FIS) | c7i.large, us-east-1a | 12:09:05 | 12:09:30.3 (+25 s) | 12:10:09 (+64 s) | 12:10:26 (+81 s) | 12:10:56 (+111 s) | c5.large, spot | 689 | 0 | 100.00 % |
| T4 (brutal) | c5a.large, us-east-1f | 12:17:02 | 12:17:06.0 (+4 s) | 12:17:40 (+38 s) | 12:18:13 (+71 s) | 12:17:51 (+49 s) | c6a.large, spot | 570 | 1 | 99.82 % |
| R1 (real AWS reclaim, S2) | c7i-flex.large, us-east-1f | 01:23:44 (EC2 notice) | 01:23:47.1 (+3 s) | 01:24:27 (+43 s) | 01:24:43 (+59 s) | 01:25:13 (+89 s) | c5.large, spot (+ On-Demand node for the HPA pods) | 562 ¹ | 0 ¹ | 100.00 % ¹ |

¹ R1: no availability report was run (T6 was in progress); values are the fixed 300 s window after t0,
CALCULATED from the probe log ([analysis-s2.md §5](analysis-s2.md)).

- **T3:** EC2 sent the rebalance recommendation (node event 12:09:29) and the interruption notice; Karpenter
  received `spot_interrupted` at 12:09:30 (25 s after the experiment started), so the replacement was Ready
  39 s and the old node gone **86 s after the notice**, before EC2's 120 s reclaim. The instance ended
  `terminated` with reason `Client.UserInitiatedShutdown` (12:10:33): Karpenter terminated it after the drain.
- **T4:** Karpenter received the EC2 state-change message `instance_terminated` 4 s after the termination. The
  node's 3 pods were lost at once and were `Pending` until the replacement was Ready: the service ran on
  3 of 6 pods for about 60–70 s. 1 request failed, at 12:17:17.
- **Fallback observation:** in T2 and T3 the replacement was a **Spot** node every time. The `spot` NodePool
  was at its 4-vCPU limit, but Karpenter did not count the node being disrupted, and EC2 accepted a third Spot
  instance for about 80–90 s. The On-Demand fallback was therefore not triggered by the interruptions; it is
  shown by T5.
- The probe also logged 20 failures between 11:51:39 and 11:52:08, while T1 was still provisioning (no
  `spot-demo` pod Ready yet). They are outside every test window.
- **R1 (Session 2):** a genuine Spot interruption, not triggered by the project. The Spot request of the
  T2 run 3 replacement closed with `instance-terminated-no-capacity` (status at 01:23:44). Karpenter received
  `spot_interrupted` 3 s later, and the replacement was Ready at +43 s. Karpenter terminated the instance
  itself at +65 s (`Client.UserInitiatedShutdown`), 55 s before EC2's reclaim. It happened 40 s after the T6
  load started: the HPA pods that arrived meanwhile got an On-Demand node, because the Spot budget was taken
  by the replacement ([analysis-s2.md §5](analysis-s2.md)).
- **Session 2 probe start-up:** 12 failures between 01:04:41 and 01:04:58, while T1 run 2 was still
  provisioning. They are outside every test window.

## T5 — Fallback and consolidation

| Step | Time | Spot nodes | On-Demand nodes (fallback) | Karpenter node cost ($/h, Grafana) |
|---|---|---|---|---|
| Initial state | 12:23:27 (`spot` NodePool at 4 / 4 vCPU) | 2 | 0 | 0.0523 |
| inflate = 1 (fallback) | 12:23:27 scale → 12:23:33 launched `c6a.large` on-demand → 12:24:04 Ready (37 s) | 2 | 1 | 0.1288 |
| inflate = 0 (consolidation) | 12:24:49 scale → 12:26:10 consolidation decision (delete) → 12:26:41 node gone (112 s) | 2 | 0 | 0.0523 |

Costs are the dashboard's "Karpenter node cost" query, read from the Prometheus export
(`results/prometheus-S1.json`). The same capacity at On-Demand prices: 0.1615 $/h, then 0.2380 $/h.

**Replay (Session 2):**

| Step | Time | Spot nodes | On-Demand nodes (fallback) | Karpenter node cost ($/h, Grafana) |
|---|---|---|---|---|
| Initial state | 01:17:06 (`spot` NodePool at 4 / 4 vCPU) | 2 | 0 | 0.0530 |
| inflate = 1 (fallback) | 01:17:06 scale → 01:17:14 launched `c6a.large` on-demand → 01:17:47 Ready (41 s) | 2 | 1 | 0.1295 |
| inflate = 0 (consolidation) | 01:19:04 scale → 01:19:27 consolidation decision (delete) → 01:19:58 node gone (54 s) | 2 | 0 | 0.0530 |

Same capacity at On-Demand prices: 0.1698 $/h, then 0.2463 $/h (Prometheus export, Session 2).

## T6 — HPA + Karpenter (optional)

Session 2. HPA min 6, max 12, target 60 % CPU; load = 4 clients on `/burn?ms=150` from 01:23:04 to 01:35:26.
Sources: `watch-hpa-T6.log`, the T6 poll log and the Karpenter log ([data/s2/autoscaling.csv](data/s2/autoscaling.csv)).

| Time | HPA replicas (desired) | Pending pods | Nodes (spot / on-demand) | Event |
|---|---|---|---|---|
| 01:23:04 | 6 | 0 | 2 / 0 | load on |
| 01:23:41 | 6 | 0 | 2 / 0 | CPU 65 % > 60 % target |
| 01:23:57 | 8 | 3 | 2 / 0 | scale-out (2 new pods) + 1 pod evicted by R1 (in progress since 01:23:44) |
| 01:25:00 | 8 | 0 | 3 / 1 | On-Demand fallback Ready (the 3rd Spot node is the one being deleted) |
| 01:26:08 | 11 | 2 | 2 / 1 | scale-out to 11; both NodePools at their limit: 2 pods stay Pending (guardrail) |
| 01:35:26 | 11 | 2 | 2 / 1 | load off |
| 01:42:07 | 6 | 0 | 2 / 1 | scale-in at 01:41:14 (300 s stabilization window) |
| 01:47:09 | 6 | 0 | 3 / 1 | consolidation (01:46:40): 1 Spot + 1 On-Demand replaced by 1 new Spot node |
| 01:48:43 | 6 | 0 | 2 / 0 | back to Spot only (On-Demand node gone at 01:48:09) |

- Peak: 11 desired replicas, 9 Running, 2 Pending for about 16 minutes. Karpenter logged "all available
  instance types exceed limits" for both NodePools.
- Probe during T6 (01:23:04 → 01:49:05): **2 936 requests, 0 failed (100 %)**.
- Karpenter node cost during the peak: 0.1291 $/h (same capacity On-Demand: 0.2465 $/h, saving 47.6 %).

## Costs

| Item | Value | Source |
|---|---|---|
| Live hourly cost of Karpenter nodes | 0.0523 $/h (S1, 2 Spot `.large`, 12:23 and 12:27); 0.0530 $/h (S2, 01:16:30) | Grafana query (Prometheus export) |
| Same capacity at On-Demand price | 0.1615 $/h (S1); 0.1698 $/h (S2) | Grafana query (Prometheus export) |
| Savings on application nodes (%) | 67.6 % (S1) and 68.8 % (S2) live; 47.6 % during the T6 peak with 1 On-Demand node; 57–69 % per type on 2026-12-04 | Grafana / `results/prices.csv` |
| Savings on the whole cluster (%) | 29.7 % (S1), 31.1 % (S2), CALCULATED with list prices for the fixed items | [analysis-s2.md §8](analysis-s2.md) |
| 10-node projection (On-Demand / Spot / mixed, $/month) | 778.87 / 330.89 / 465.29 (2026-12-04) | `results/projection.csv` |
| Cost of the test sessions, CALCULATED | ≈ $0.37 (S1) + ≈ $0.37 (S2) = **≈ $0.74** (lifetimes × list prices, incl. $0.10 for FIS in S1) | [analysis-s1.md §5](analysis-s1.md), [analysis-s2.md §8](analysis-s2.md) |
| Cost of the test sessions, AWS-reported (MEASURED by AWS, provisional) | **$0.25** (2026-12-05, S1) + **$0.37** (2026-12-06, S2) = **$0.62** before credits; $0.62 promotional credits → **$0.00 net**. By service: EC2-Instances $0.31, EKS $0.26, VPC $0.03, EC2-Other $0.02, others $0.00 | Cost Explorer, daily by service, read 2026-12-07: **account-level** (not filtered on the project tag), rounded, provisional ([data/campaign/billing/](data/campaign/billing/), screenshots in [figures/campaign/screenshots/](figures/campaign/screenshots/)) |
| Calculated vs AWS-reported | S1 −$0.12 (no FIS line −$0.10, unexplained; EKS hours −$0.017; rounding −$0.006); S2 ≈ $0.00 (offsetting differences) | [analysis-s2.md §11](analysis-s2.md#11-calculated-vs-aws-reported-cost-campaign), figure [c3](figures/campaign/c3-cost-calculated-vs-aws-reported.png) |
