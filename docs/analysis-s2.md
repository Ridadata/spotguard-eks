# Session 2 analysis (2026-12-06) and campaign comparison

Session 2 ran T1 (run 2), **T2 run 3**, a T5 replay and **T6** (HPA + Karpenter under load). During T6, AWS
reclaimed one of our Spot instances for real. That run is called **R1**: a genuine Spot interruption, not
triggered by the project. Data classes as in [analysis-s1.md](analysis-s1.md): **MEASURED**, **CALCULATED**,
**PROJECTION**.

## 1. Data and reproducibility

| What | Where | In Git? |
|---|---|---|
| Probe log, T2 run 3 availability report, Prometheus exports (12 dashboard queries + HPA series), watch logs, timelines, ID-free Karpenter decision extract, EC2 evidence for R1 | [`data/s2/raw/`](data/s2/raw/) | yes (no account ID, ARN or e-mail: checked) |
| Curated milestones, each row citing its raw source; `meta.json` (day, markers, files) | [`data/s2/`](data/s2/) | yes |
| Derived tables (generated) | [`data/s2/derived/`](data/s2/derived/), [`data/campaign/`](data/campaign/) | yes |
| Figures (300 dpi PNG, generated) | [`figures/s2/`](figures/s2/), [`figures/campaign/`](figures/campaign/) | yes |
| Live screenshots taken during the session (terminal panes, Grafana, app, consoles after cleanup) | [`figures/s2/screenshots/`](figures/s2/screenshots/) | yes (account ID blacked out in the console capture) |
| Kubernetes events, full Karpenter controller log, eksctl and session logs, NodeClaim/node/pod/HPA captures | [`data/s2/raw/exports/`](data/s2/raw/exports/) | yes, **masked** (account IDs → `************`) |
| The same files unmasked | `results/s2/` and `results/archive/S2-2026-12-06.tar.gz` (+ `.SHA256SUMS`) | **no**: they contain the account ID |

`make analyze` regenerates every figure and derived table, offline. `tests/test_analyze_session.py` checks
that both datasets still give the published values.

## 2. Figures

| File | Content | Class |
|---|---|---|
| [`s2/dashboard-overview.png`](figures/s2/dashboard-overview.png), [`s2/dashboard/`](figures/s2/dashboard/) | The 12 dashboard panels over Session 2, with the test triggers | MEASURED |
| [`s2/a3-traffic-around-interruptions.png`](figures/s2/a3-traffic-around-interruptions.png) | Requests per 10 s by the node that answered, T2 run 3 and R1 (incl. the On-Demand fallback node) | MEASURED |
| [`s2/a4-cost-application-vs-cluster.png`](figures/s2/a4-cost-application-vs-cluster.png) | Application-node vs whole-cluster cost, Session 2 steady state | MEASURED + CALCULATED |
| [`s2/a6-t6-autoscaling.png`](figures/s2/a6-t6-autoscaling.png) | T6: HPA CPU signal, desired / Running / Pending pods, Spot and On-Demand nodes | MEASURED |
| [`campaign/c1-availability-all-interruptions.png`](figures/campaign/c1-availability-all-interruptions.png) | Failed requests and availability for all 6 interruption runs, same 300 s window | CALCULATED from MEASURED |
| [`campaign/c2-milestones-all-interruptions.png`](figures/campaign/c2-milestones-all-interruptions.png) | t0 → t1 → t2 → t3 and t4 for all 6 runs, with the EC2 reclaim deadline for T3 and R1 | MEASURED timestamps, CALCULATED durations |

**Live screenshots (operator, during the session),** in [`figures/s2/screenshots/`](figures/s2/screenshots/).
They illustrate; every number above comes from the exported files.

| File | What it shows | When (UTC) |
|---|---|---|
| `01-t1-provisioning-terminal-panes.png` | 4 panes: Spot nodes joining, probe `OK … capacity=spot`, Karpenter `launched` / `initialized` | 01:05 (T1) |
| `02-app-page-served-by-spot-pod.png` | The app page with the SPOT badge, pod, node, type, zone, NodePool | after T1 |
| `03-…` / `04-grafana-after-t2-run3*.png` | Dashboard after T2 run 3: 2 Spot / 0 On-Demand, $0.0530/h vs $0.1698/h, 68.8 % | ~01:11 |
| `05-…` / `06-r1-real-interruption-and-t6-scale-out-panes*.png` | **R1 live**: Karpenter `initiating delete from interruption message`, Spot replacement + On-Demand fallback, probe all `OK`, HPA 8 replicas, 2 Pending | 01:25:34–01:26:00 |
| `07-eks-node-viewer-after-t6-return.png` | eks-node-viewer: system node + 2 Spot nodes after the return, prices per node | ~01:50 |
| `08-grafana-whole-session-2.png` | Dashboard over the whole session (T2 run 3, T5, R1 + T6, return) | ~01:51 |
| `09-cleanup-in-progress-system-node-only.png` | During `make cleanup`: Karpenter nodes gone, only the system node left | ~01:57 |
| `10-cleanup-result-make-leftovers.png` | `make leftovers`: `RESULT: nothing left. ✅` | after 02:16 |
| `11-ec2-instances-all-terminated.png`, `12-eks-no-cluster-after-cleanup.png` | EC2 (tag `project = spotguard`): all terminated; EKS: 0 clusters | 02:35 |

## 3. T1 run 2: provisioning

`make deploy` started at 01:04:00. Karpenter launched 2 Spot NodeClaims (c5.large us-east-1c, c5a.large
us-east-1f), **Ready 39 and 38 s** after creation (S1: 32 and 37 s), and the 6-pod rollout completed at
01:05:11 (**71 s**, the same as S1). MEASURED ([provisioning.csv](data/s2/provisioning.csv)).

## 4. T2 run 3 and repeatability (n = 3)

| Milestone after t0 | Run 1 (S1) | Run 2 (S1) | **Run 3 (S2)** | Mean (min–max) |
|---|---|---|---|---|
| t1: message received, node tainted | 2.7 s | 2.1 s | **1.8 s** | 2.2 s (1.8–2.7) |
| t2: replacement node Ready | 41.1 s | 41.2 s | **33.1 s** | 38.5 s (33.1–41.2) |
| t3: last pod Running again | 59 s | 59 s | **48 s** | 55.3 s (48–59) |
| t4: old node gone | 87.1 s | 92.4 s | **78.6 s** | 86.0 s (78.6–92.4) |
| Replacement | c6a.large Spot | c5a.large Spot | **c7i-flex.large Spot** | always Spot |
| Requests / failed (300 s) | 589 / 0 | 590 / 0 | **580 / 0** | 0 failures |

The milestones are MEASURED; the durations, means and ranges are CALCULATED
([t2-repeatability.csv](data/campaign/t2-repeatability.csv)). During the session, the availability report
for run 3 printed **625 / 625 = 100.00 %** (t0 → report). Run 3 was about 8 s faster to Ready than runs 1
and 2. With three runs, that is run-to-run variation (instance type, boot time), not a trend.

## 5. R1: a genuine AWS Spot interruption (during T6)

**Evidence (MEASURED, [R1-ec2-evidence.txt](data/s2/raw/R1-ec2-evidence.txt)):**
- The Spot instance request of node `spot-87g52` (c7i-flex.large, us-east-1f) is closed with status
  **`instance-terminated-no-capacity`**, last updated at 01:23:44. EC2 reclaimed the capacity.
- No simulation, FIS or termination command ran between 01:19:04 and 01:35:26.
- The node was 14 minutes old: it was the replacement launched by T2 run 3.

| Milestone (t0 = EC2 notice, 01:23:44) | R1 | T3 (FIS), for comparison |
|---|---|---|
| Karpenter receives `spot_interrupted`, taints the node | **+3.1 s** | (FIS delivered the notice at +25 s after the experiment start) |
| Replacement Spot NodeClaim launched (c5.large) | +8.1 s | |
| Replacement node Ready | **+42.7 s** | 39.0 s after the notice |
| Last displaced pod Running again | +59 s | 56 s after the notice |
| Instance terminated **by Karpenter** (`Client.UserInitiatedShutdown`) | **+65 s** (55 s before the 120 s reclaim) | 63 s after the notice |
| Old node gone | **+88.8 s** | 85.7 s after the notice |
| Requests / failed (300 s) | 562 / **0** (100 %) | 590 / 0 |

**Findings**

1. **The real interruption confirms the simulated and FIS results.** It followed the same path: notice →
   taint → replacement Ready in about 40 s → drain one pod at a time → old node gone about 30 s before the
   reclaim. No request failed. Karpenter ended the instance itself, as in T3.
2. **It hit during a scale-out, and the fallback did its job.** Timeline
   ([R1-timeline.txt](data/s2/raw/R1-timeline.txt)):
   - At 01:23:48, Karpenter asked for one Spot node for the first evicted pod. The `spot` budget was
     4 − 2 = 2 vCPU: the deleting node is not counted ([analysis-s1.md §4](analysis-s1.md)).
   - At 01:23:57, the HPA added 2 pods. With the Spot budget now used up by the node being launched, Karpenter
     chose the **`on-demand` NodePool** (launched at 01:24:01.7).
   - The kube-scheduler then placed pods wherever a node was Ready first. The 2 new pods and the first evicted
     pod went to the Spot replacement. The 2 later evictions went to the On-Demand node (yellow in figure a3).
3. **Interpretation limit:** R1 is one event. It shows the mechanism works against a real reclaim; it says
   nothing about how often reclaims happen. Its "time below desired" is not comparable with the other runs,
   because the HPA raised the desired count at the same time.

## 6. T5 replay: fallback by NodePool limit, then consolidation

| | S1 | S2 | Class |
|---|---|---|---|
| `inflate=1` → On-Demand NodeClaim launched | 6.5 s | 8.0 s | MEASURED times, CALCULATED durations |
| `inflate=1` → node Ready | 37 s | 40.6 s | |
| Instance | c6a.large On-Demand, us-east-1f | c6a.large On-Demand, us-east-1f | MEASURED |
| `inflate=0` → consolidation decision (`Empty`, delete) | 80.9 s | 23.4 s | |
| `inflate=0` → node gone | 111.6 s | 53.6 s | |

The fallback behaves the same in both runs. The consolidation decision came about 1 minute earlier in S2.
The Karpenter log records the decision but not the reason for its timing; with two runs, the difference is
reported, not explained ([fallback.csv](data/s2/fallback.csv)).

## 7. T6: HPA + Karpenter under load

HPA `min 6, max 12, target 60 %` ([k8s/70-hpa.yaml](../k8s/70-hpa.yaml)); load = 4 clients on `/burn`.
Times after t0 = load on (01:23:04). MEASURED times, CALCULATED durations
([autoscaling.csv](data/s2/autoscaling.csv), [T6-timeline.txt](data/s2/raw/T6-timeline.txt), figure a6).

| Phase | Time | After t0 |
|---|---|---|
| CPU above target (65 % of request) | 01:23:41 | +37 s |
| Scale-out 6 → 8 (2 pods created) | 01:23:57 | +53 s |
| On-Demand fallback node launched (Spot NodePool at 4/4 vCPU) | 01:24:01.7 | +58 s |
| Scale-out 8 → 11 (3 pods: 1 placed, **2 Pending**) | 01:25:27 | +143 s |
| Karpenter refuses more nodes: "all available instance types exceed limits" for both NodePools | 01:25:28.8 → 01:41:09 (190 log lines) | |
| Load off | 01:35:26 | +12 min 22 s |
| Scale-in 11 → 6 | 01:41:14 | 348 s after load off |
| Consolidation decision: replace 2 nodes (1 Spot + 1 On-Demand) with 1 Spot | 01:46:39.8 | 326 s after scale-in |
| Back to 2 Spot / 0 On-Demand | 01:48:08.8 | 12 min 43 s after load off |

**Summary over T6 (01:23:04 → 01:49:05, [t6-summary.csv](data/s2/derived/t6-summary.csv), CALCULATED from
MEASURED):** HPA peak 11 replicas, 9 Running, at most 3 Pending; On-Demand node present for about 24 min;
**2 936 requests, 0 failed (100 %)**.

**Findings**

1. **Autoscaling works end to end.** The HPA reacted within about a minute; Karpenter added capacity within
   seconds of the new pods appearing.
2. **The NodePool limits are a working cost guardrail.** At the peak, the cluster ran 2 Spot + 1 On-Demand
   application nodes (= 4 + 2 vCPU, both limits reached). Karpenter refused every further node for about
   16 minutes and logged why, so 2 pods stayed `Pending`. The extra demand cost nothing.
3. **The HPA stopped at 11, not 12 (max).** The 9 Running pods averaged 65–68 % CPU. For scale-up, the
   HPA counts pods without metrics (the 2 Pending ones) as using 0 % of their request (documented Kubernetes
   algorithm): (9 × ~67 % + 2 × 0 %) / 11 ≈ 55 %, below the 60 % target, so no further scale-up
   (CALCULATED). This explains the plateau; it is not a fault.
4. **The return to Spot took longer than the load.**
   - The HPA's default scale-down stabilisation window (300 s) delayed the scale-in by about 6 minutes.
   - Consolidation acted about 5.4 minutes later. It took one *multi-node* decision: replace the On-Demand
     node and one Spot node with a single new Spot node (`Underutilized`, savings $0.08/h in the log).
   - Meanwhile the On-Demand node ran at the On-Demand price. The cost panel read **$0.1291/h vs $0.2465/h**
     for the same capacity at On-Demand prices, a 47.6 % saving, down from 68.8 % at steady state.
5. **Recovery under load:** R1 (section 5) happened in the first minute of T6 and cost no request.

## 8. Costs (Session 2)

| | Spot design | Same capacity On-Demand | Saving | Class |
|---|---|---|---|---|
| Application nodes, steady state (01:16:30, 2 Spot `.large`) | **$0.0530/h** | $0.1698/h | **68.8 %** | MEASURED (Karpenter price estimates) |
| Application nodes during the T6 peak (2 Spot + 1 On-Demand) | $0.1291/h | $0.2465/h | 47.6 % | MEASURED |
| Whole cluster, steady state | $0.2589/h | $0.3757/h | **31.1 %** | CALCULATED (list prices for the fixed items) |

The steady-state saving is consistent with Session 1 (67.6 % application, 29.7 % whole cluster).
The details are in [cost-breakdown.csv](data/s2/derived/cost-breakdown.csv).

**Cost of Session 2: about $0.37** (CALCULATED from each resource's lifetime and list prices; cluster
lifetime 00:32:28 → 02:16:18, 1 h 44 min):
- control plane ~1.6 h ≈ $0.16, system node ~1.25 h ≈ $0.10;
- five Spot nodes, about 108 node-minutes in total ≈ $0.05;
- two On-Demand fallback nodes (c6a.large), 27 node-minutes ≈ $0.03;
- public IPv4 ≈ $0.02, EBS < $0.01, no FIS.

**Billed cost:** not measured yet. Read Cost Explorer ≥ 24 h after the session, grouped by service and
purchase option, filtered on `project = spotguard`.

## 9. Incidents and caveats

- **`make monitoring` failed once** with `http2: client connection lost` during the Helm pre-install hook
  (00:50:05 → 00:54:12). The same approved command was rerun and succeeded (00:56:58 → 01:00:04). Transient
  API-server connection issue; it cost about 7 minutes of cluster time. Documented in
  [troubleshooting.md](troubleshooting.md).
- The T6 poll loop waited for HPA desired = 12, which never happened (finding 3 above). Its 10-minute cap
  ended the hold; no measurement depends on it.
- **The probe logged 12 failures from 01:04:41 to 01:04:58, during the T1 deployment.** No `spot-demo` pod
  was Ready yet; these failures fall outside every test window.
- **Same counter caveat as S1** ([analysis-s1.md §6](analysis-s1.md)): `increase()` panels miss counters
  born at 1. Event counts come from the Karpenter log.
- **Sample sizes:** n = 3 for T2, n = 1 for T3, T4 and R1; T6 ran once.

## 10. Campaign conclusion (S1 + S2)

| Claim | Evidence | Status |
|---|---|---|
| A Spot interruption with notice costs no request | T2 ×3, T3 (FIS), R1 (real): 6 runs, 0 failed requests in 300 s windows | ✅ demonstrated |
| Replacement Ready about 40 s after the notice, old node gone before the 120 s reclaim | 33–43 s; old node gone 79–92 s after the notice | ✅ demonstrated |
| The notice is what makes the difference | T4 without notice: 1 failed request, 3/6 pods for about 60 s | ✅ demonstrated |
| On-Demand fallback when Spot cannot be used | T5 ×2 (limit), and R1 + T6 (budget used by a replacement) | ✅ demonstrated |
| Return to Spot by consolidation | T5 ×2, T6 (multi-node replace) | ✅ demonstrated |
| Cost guardrail under load | T6: limits held, 2 pods Pending, no extra node | ✅ demonstrated |
| Savings on application nodes | 67.6 % (S1), 68.8 % (S2) MEASURED | ✅ |
| Billed cost of the sessions | Cost Explorer | ⏳ after 24 h |
