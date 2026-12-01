# Results (fill in during the tests)

Times in UTC, as printed by the probe and Karpenter. Never invent a value: leave a cell empty until measured.
Account IDs and ARNs must not appear here.

## Environment

| Item | Value |
|---|---|
| Date(s) of the measurements | |
| Region | us-east-1 |
| EKS / Karpenter / kube-prometheus-stack | 1.36 / 1.15.3 / 94.3.0 |
| Account vCPU quotas (On-Demand / Spot) | / |
| NodePool limits (spot / on-demand) | 4 / 2 |

## T1 — Provisioning

| NodeClaim | Type | Capacity | Zone | Price ($/h) | Created | Ready | Delay (s) |
|---|---|---|---|---|---|---|---|
| | | spot | | | | | |
| | | spot | | | | | |

## T2, T3, T4 — Interruptions

| Test / run | Target node (type, zone) | t0 trigger | t1 cordon | t2 new node Ready | t3 pods Running | t4 old node gone | Replacement (type, capacity) | Requests | Failures | Availability |
|---|---|---|---|---|---|---|---|---|---|---|
| T2 run 1 (SQS) | | | | | | | | | | |
| T2 run 2 (SQS) | | | | | | | | | | |
| T2 run 3 (SQS) | | | | | | | | | | |
| T3 (AWS FIS) | | | | | | | | | | |
| T4 (brutal) | | | | | | | | | | |

## T5 — Fallback and consolidation

| Step | Time | Spot nodes | On-Demand nodes (fallback) | Karpenter node cost ($/h, Grafana) |
|---|---|---|---|---|
| Initial state | | 2 | 0 | |
| inflate = 1 (fallback) | | 2 | 1 | |
| inflate = 0 (consolidation) | | 2 | 0 | |

## T6 — HPA + Karpenter (optional)

| Time | HPA replicas | Pending pods | Nodes (spot / on-demand) |
|---|---|---|---|
| | | | |

## Costs

| Item | Value | Source |
|---|---|---|
| Live hourly cost of Karpenter nodes | | Grafana |
| Same capacity at On-Demand price | | Grafana |
| Savings on application nodes (%) | | Grafana / `results/prices.csv` |
| 10-node projection (On-Demand / Spot / mixed, $/month) | | `results/projection.csv` |
| Real cost of the project | | Cost Explorer (≥ 24 h after the last session) |
