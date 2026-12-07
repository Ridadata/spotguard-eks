# Session 1 analysis (2026-12-05)

Session 1 ran tests T1 to T5 on a real EKS cluster for 1 h 23 min. Session 2 and the comparison of all six
interruption runs are in [analysis-s2.md](analysis-s2.md). Every number below carries its data class:

| Class | Meaning |
|---|---|
| **MEASURED** | Taken as-is from the session exports: probe log, Karpenter timestamps, Prometheus series, AWS price APIs |
| **CALCULATED** | Derived from measured data (durations, fixed-window availability) or from AWS public list prices |
| **PROJECTION** | A configuration that did not run (10-node cluster) |
| **MEASURED (AWS-reported)** | Billing figures reported by AWS Cost Explorer: account-level (not filtered on the project tag), rounded and provisional until the invoice. Kept separate from the CALCULATED session costs |

Nothing here is estimated where a measurement exists, and nothing missing has been filled in. In particular,
there are **no Grafana screenshots** of Session 1: the panels are rebuilt from the exported Prometheus series
(live screenshots exist for Session 2: [figures/s2/screenshots/](figures/s2/screenshots/)).

## 1. Data and reproducibility

| What | Where | In Git? |
|---|---|---|
| Probe log (every request), Prometheus export of the 12 dashboard queries, watch logs, timelines, price files | [`data/s1/raw/`](data/s1/raw/) | yes (no account ID, ARN or e-mail: checked) |
| Curated milestones, each row citing its raw source | [`data/s1/*.csv`](data/s1/) | yes |
| Derived tables (generated) | [`data/s1/derived/`](data/s1/derived/) | yes |
| Figures (300 dpi PNG, generated) | [`figures/s1/`](figures/s1/) | yes |
| Kubernetes events, full Karpenter controller log, eksctl and session logs, NodeClaim/node/pod captures | [`data/s1/raw/exports/`](data/s1/raw/exports/) | yes, **masked** (account IDs → `************`) |
| The same files unmasked | `results/` and `results/archive/S1-2026-12-05.tar.gz` (+ `.SHA256SUMS`) | **no**: they contain the account ID. Keep a private copy off the laptop |

Regenerate the figures and derived tables, offline: `make analyze` (or
`~/.venvs/spot/bin/python scripts/analyze_session.py`). `tests/test_analyze_session.py` checks that the
dataset still gives the published values.

## 2. Figures

| File | Content | Class |
|---|---|---|
| [`a0-spot-vs-on-demand-prices.png`](figures/s1/a0-spot-vs-on-demand-prices.png) | Spot vs On-Demand price for 10 instance types (`make costs`, 2026-12-04) | MEASURED |
| [`dashboard-overview.png`](figures/s1/dashboard-overview.png) | All 12 SpotGuard dashboard panels over the session, with the test triggers | MEASURED |
| [`dashboard/d01…d12`](figures/s1/dashboard/) | Each panel alone, report size | MEASURED |
| [`a1-availability-t2-t3-t4.png`](figures/s1/a1-availability-t2-t3-t4.png) | Failed requests and availability, same 300 s window for every test | CALCULATED from MEASURED |
| [`a2-interruption-milestones.png`](figures/s1/a2-interruption-milestones.png) | t0 → t1 → t2 → t3 and t4 for each interruption test | MEASURED timestamps, CALCULATED durations |
| [`a3-traffic-around-interruptions.png`](figures/s1/a3-traffic-around-interruptions.png) | Requests per 10 s by the node that answered (interrupted, surviving, replacement) and failures | MEASURED |
| [`a4-cost-application-vs-cluster.png`](figures/s1/a4-cost-application-vs-cluster.png) | Application-node cost vs whole-cluster cost, Spot vs On-Demand | MEASURED + CALCULATED |
| [`a5-projection-10-nodes.png`](figures/s1/a5-projection-10-nodes.png) | 10-node cluster, three purchasing options | PROJECTION |

## 3. T2, T3 and T4 compared

Window for requests and availability: the same **300 s after t0** for every test (CALCULATED from the probe
log). The values printed during the session (window t0 → report time) are in [RESULTS.md](RESULTS.md).

| | T2 run 1 (SQS) | T2 run 2 (SQS) | T3 (AWS FIS) | T4 (no notice) |
|---|---|---|---|---|
| Message received by Karpenter | `spot_interrupted` | `spot_interrupted` | `spot_interrupted` (+ rebalance recommendation) | `instance_terminated` |
| t1: message received, node tainted | +2.7 s | +2.1 s | +25.3 s (FIS delivery; = notice) | +4.0 s |
| t2: replacement node Ready | +41.1 s | +41.2 s | +64.3 s (**39.0 s after the notice**) | +38.4 s |
| t3: last pod Running again | +59 s | +59 s | +81 s (56 s after the notice) | +71 s |
| t4: old node gone | +87.1 s | +92.4 s | +111.0 s (**85.7 s after the notice**, EC2 reclaim at 120 s) | +49.1 s |
| Replacement | c6a.large **Spot** | c5a.large **Spot** | c5.large **Spot** | c6a.large **Spot** |
| Lowest pods available (of 6), Prometheus 15 s | 5 | 5 | 5 | **3** |
| Time below 6 pods (15 s resolution) | ~45 s | ~45 s | ~45 s | ~60 s |
| Requests / failed (300 s) | 589 / 0 | 590 / 0 | 590 / 0 | 586 / **1** |
| Availability (300 s) | **100 %** | **100 %** | **100 %** | **99.83 %** |

**Findings**

1. **With a notice (T2, T3), Karpenter replaces before it removes.** The replacement node was Ready about
   40 s after the notice in all three runs, while the interrupted node kept serving (figure a3: the orange
   share continues until t3). Pods moved one at a time, as the PDB requires: never fewer than 5 of 6, and
   **no request failed**.
2. **FIS behaves like the SQS simulation once the notice arrives.** FIS adds about 25 s to deliver the
   notice; after it, the timings match T2 (39 s vs 41 s to Ready). EC2 ended the instance with
   `Client.UserInitiatedShutdown` at 12:10:33: Karpenter terminated it itself, **57 s before EC2's reclaim
   deadline** (12:11:30), and the node object was gone 34 s before it.
3. **Without notice (T4), the pods are lost first and replaced afterwards.** Karpenter learned of the loss in
   4 s (EC2 state-change event through EventBridge and SQS) and the replacement was Ready as fast as in T2
   (38 s). But the 3 pods were already gone: the service ran on 3 of 6 pods for about a minute, and 1 request
   failed while the Service still pointed at a dead endpoint.
4. **Why T4 still looks good:** the probe sends about 2 requests/s, and the 3 surviving pods absorbed the
   load. The failures in T4 scale with traffic and with how long dead endpoints stay in the Service; with the
   notice, that window does not exist. The comparison that matters is **0 failures and 5/6 capacity with a
   notice vs. failures and 3/6 capacity without it**.
5. **Repeatability:** the two T2 runs differ by less than 1 s on every milestone except t4 (87 s vs 92 s).

**Limits of these measurements:** n = 2 for T2 and n = 1 for T3 and T4. A single failure is 0.17 % of a
300 s window at 2 requests/s. Pod counts come at the 15 s Prometheus resolution. One region, one quiet
period, `.large` nodes only.

## 4. Why T2 and T3 got Spot replacements, not the On-Demand fallback

**Observed (MEASURED):** in each interruption the "Spot nodes" panel climbs to **3**, the "On-Demand
nodes" panel stays at 0, and the replacement NodeClaim has `capacity=spot`. testing.md had predicted an
On-Demand replacement, because the `spot` NodePool was at its 4-vCPU limit.

**Mechanism (Karpenter source, core v1.15.1, used by provider v1.15.3):**

1. On the interruption message, Karpenter taints the node and marks it for deletion.
2. In the provisioner, the pods of deleting nodes are rescheduled, and the scheduler is created with
   **`nodes.Active()`** only, the nodes *not* marked for deletion
   ([provisioner.go L393–417](https://github.com/kubernetes-sigs/karpenter/blob/v1.15.1/pkg/controllers/provisioning/provisioner.go#L393-L417)).
3. The scheduler's limit budget starts from the NodePool's `spec.limits` and subtracts the capacity of those
   active nodes only
   ([scheduler.go L206–207](https://github.com/kubernetes-sigs/karpenter/blob/v1.15.1/pkg/controllers/provisioning/scheduling/scheduler.go#L206-L207),
   [L868–869](https://github.com/kubernetes-sigs/karpenter/blob/v1.15.1/pkg/controllers/provisioning/scheduling/scheduler.go#L868-L869)).
4. So the `spot` NodePool had 4 − 2 (the surviving node) = **2 vCPU** of budget left: room for one `.large`.
   The `spot` NodePool has the higher weight (100 vs 10), so the replacement was Spot.

**EC2's side:** for about 80–90 s, three Spot instances (6 vCPU) ran while the account's Spot quota was 5
vCPU, and EC2 accepted the request. AWS does not document how strictly that quota is enforced. This is an
observation, not a guarantee.

**When the fallback does happen:**
- EC2 refuses the Spot request (`InsufficientInstanceCapacity`, `MaxSpotInstanceCountExceeded`). Karpenter
  then caches that offering as unavailable and uses the `on-demand` NodePool.
- Or the *active* Spot nodes already use the whole limit. T5 shows this: +1 vCPU with 4 of 4 used gave an
  On-Demand node launched in 6 s, Ready in 37 s, and removed by consolidation 112 s after the load ended.

**Consequence for the design:** NodePool `limits.cpu` is not a hard cap while nodes are being replaced. Usage
can briefly reach the limit plus the capacity of the nodes being deleted. The vCPU quota is the only hard cap,
and even that was briefly exceeded here.

## 5. Costs: application savings vs total cost

| | Spot design | Same capacity On-Demand | Saving | Class |
|---|---|---|---|---|
| Application nodes (2 × `.large`, 12:23 UTC) | **$0.0523/h** | $0.1615/h | **67.6 %** | MEASURED (Karpenter price estimates; the chosen nodes' live Spot prices were $0.0255 and $0.0253/h) |
| EKS control plane | $0.1000/h | $0.1000/h | – | CALCULATED (list price) |
| System node `t3.large` On-Demand | $0.0832/h | $0.0832/h | – | CALCULATED (list price) |
| Public IPv4 (3) + EBS gp3 (70 GB) | $0.0227/h | $0.0227/h | – | CALCULATED (list prices) |
| **Whole cluster** | **$0.2582/h** | **$0.3674/h** | **29.7 %** | CALCULATED |
| 10-node cluster (2026-12-04 prices) | $331/month | $779/month | 57.5 % (nodes −63.5 %) | PROJECTION |

- **Two different numbers, both right.** The **67.6 %** applies to the capacity that can run on Spot. At this
  size, the fixed items (control plane and the On-Demand system node) are **80 %** of the Spot design's hourly
  cost, so the whole-cluster saving is **29.7 %**. It grows with the number of application nodes: about 57 %
  for 10 nodes (PROJECTION).
- **Cost of Session 1: about $0.37** (CALCULATED from each node's lifetime and list prices):
  - control plane ~1.3 h ≈ $0.13, system node ~1.0 h ≈ $0.08;
  - six Spot nodes, 84 node-minutes in total ≈ $0.04, fallback node 3 min < $0.01;
  - public IPv4 ≈ $0.01, EBS < $0.01, FIS ≈ $0.10 (1 action-minute).
- **AWS-reported charge for 2026-12-05: $0.25** before credits (Cost Explorer, read 2026-12-07; account-level,
  not filtered on the project tag, rounded, provisional). That is $0.12 below the calculated $0.37:
  - −$0.100: no FIS line appears in the bill (not explained by the available data);
  - −$0.017: the billed EKS hours (1.13 h) match the control plane's life, not our wider eksctl window (1.31 h);
  - −$0.006: rounding of the other items.

  The calculated figure above is kept as published. Reconciliation:
  [analysis-s2.md §11](analysis-s2.md#11-calculated-vs-aws-reported-cost-campaign).

## 6. Instrumentation caveats

- **Counters born at 1:** the "Interruption messages" and "Nodes disrupted" panels use `increase()`, which
  cannot see a counter that first appears with the value 1. The first `spot_interrupted` (T2 run 1) and the
  `rebalance_recommendation` (T3) are therefore missing from those panels, although the Karpenter logs record
  them. Use the logs (or `resets`-aware queries) for event counts.
- **Extrapolation:** `increase()` values are not integers (for example 2.11), because Prometheus extrapolates
  to the edges of the window.
- **Probe start-up:** the probe logged 20 failures between 11:51:39 and 11:52:08, while T1 was still
  provisioning (no pod Ready yet). They are outside every test window.
