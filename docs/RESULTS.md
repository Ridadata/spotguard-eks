# Results (fill in during the tests)

Times in UTC, as printed by the probe and Karpenter. Never invent a value: leave a cell empty until measured.
Account IDs and ARNs must not appear here. Comparison, figures and data classes: [analysis-s1.md](analysis-s1.md).

## Environment

| Item | Value |
|---|---|
| Date(s) of the measurements | 2026-12-05 (Session 1, cluster created 11:25:55, tests 11:51–12:27 UTC) |
| Region | us-east-1 (eksctl VPC in us-east-1a / us-east-1f, public subnets) |
| EKS / Karpenter / kube-prometheus-stack | 1.36 (v1.36.5-eks) / 1.15.3 / 94.3.0; AMI `al2023@v20261119` |
| Account vCPU quotas (On-Demand / Spot) | 5 / 5 |
| NodePool limits (spot / on-demand) | 4 / 2 |

## T1 — Provisioning

`make deploy` started at 11:51:13; the rollout of the 6 pods completed at 11:52:24 (71 s).

| NodeClaim | Type | Capacity | Zone | Price ($/h) | Created | Ready | Delay (s) |
|---|---|---|---|---|---|---|---|
| spot-gc78x | c7i.large | spot | us-east-1a | 0.0255 | 11:51:32 | 11:52:04 | 32 |
| spot-hbklr | c5a.large | spot | us-east-1f | 0.0253 | 11:51:32 | 11:52:09 | 37 |

Prices: `describe-spot-price-history` for that type and zone at 11:53. Each node ran 3 `spot-demo` pods.

## T2, T3, T4 — Interruptions

t1 is the time Karpenter received the message and **tainted** the node (Karpenter taints with
`karpenter.sh/disrupted:NoSchedule`; it does not cordon, so `SchedulingDisabled` never appears). Delays in
parentheses are counted from t0. Requests are counted from t0 to the availability report at the end of the
observation window (steady state, then 3 minutes without NodeClaim changes).

| Test / run | Target node (type, zone) | t0 trigger | t1 cordon | t2 new node Ready | t3 pods Running | t4 old node gone | Replacement (type, capacity) | Requests | Failures | Availability |
|---|---|---|---|---|---|---|---|---|---|---|
| T2 run 1 (SQS) | c5a.large, us-east-1f | 11:54:38 | 11:54:40.7 (+2 s) | 11:55:19 (+41 s) | 11:55:37 (+59 s) | 11:56:05 (+87 s) | c6a.large, spot | 662 | 0 | 100.00 % |
| T2 run 2 (SQS) | c6a.large, us-east-1f | 12:01:48 | 12:01:50.1 (+2 s) | 12:02:29 (+41 s) | 12:02:47 (+59 s) | 12:03:20 (+92 s) | c5a.large, spot | 667 | 0 | 100.00 % |
| T2 run 3 (SQS) | | | | | | | | | | |
| T3 (AWS FIS) | c7i.large, us-east-1a | 12:09:05 | 12:09:30.3 (+25 s) | 12:10:09 (+64 s) | 12:10:26 (+81 s) | 12:10:56 (+111 s) | c5.large, spot | 689 | 0 | 100.00 % |
| T4 (brutal) | c5a.large, us-east-1f | 12:17:02 | 12:17:06.0 (+4 s) | 12:17:40 (+38 s) | 12:18:13 (+71 s) | 12:17:51 (+49 s) | c6a.large, spot | 570 | 1 | 99.82 % |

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

## T5 — Fallback and consolidation

| Step | Time | Spot nodes | On-Demand nodes (fallback) | Karpenter node cost ($/h, Grafana) |
|---|---|---|---|---|
| Initial state | 12:23:27 (`spot` NodePool at 4 / 4 vCPU) | 2 | 0 | 0.0523 |
| inflate = 1 (fallback) | 12:23:27 scale → 12:23:33 launched `c6a.large` on-demand → 12:24:04 Ready (37 s) | 2 | 1 | 0.1288 |
| inflate = 0 (consolidation) | 12:24:49 scale → 12:26:10 consolidation decision (delete) → 12:26:41 node gone (112 s) | 2 | 0 | 0.0523 |

Costs are the dashboard's "Karpenter node cost" query, read from the Prometheus export
(`results/prometheus-S1.json`). The same capacity at On-Demand prices: 0.1615 $/h, then 0.2380 $/h.

## T6 — HPA + Karpenter (optional)

Not run in Session 1 (deferred).

| Time | HPA replicas | Pending pods | Nodes (spot / on-demand) |
|---|---|---|---|
| | | | |

## Costs

| Item | Value | Source |
|---|---|---|
| Live hourly cost of Karpenter nodes | 0.0523 $/h (2 Spot `.large`, 12:23 and 12:27) | Grafana query (Prometheus export) |
| Same capacity at On-Demand price | 0.1615 $/h | Grafana query (Prometheus export) |
| Savings on application nodes (%) | 67.6 % live; 57–69 % per type on 2026-12-04 | Grafana / `results/prices.csv` |
| 10-node projection (On-Demand / Spot / mixed, $/month) | 778.87 / 330.89 / 465.29 (2026-12-04) | `results/projection.csv` |
| Real cost of the project | | Cost Explorer (≥ 24 h after the last session) |
