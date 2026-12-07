# Test campaign: interruption tolerance (T1–T6)

Every test script prints a **t0** timestamp (RFC 3339, UTC). Pass it to the availability report so the
measurement starts at the test instead of being diluted by steady-state traffic:

```bash
./scripts/availability-report.sh 2026-12-05T14:03:00Z   # or: make report SINCE=<t0>
```

Times shown by the probe and by Karpenter are **UTC**. Record every result in [RESULTS.md](RESULTS.md),
and repeat T2 two or three times when the budget allows (report the median).

**Initial state for T2–T5:** 2 Spot nodes, 6 `spot-demo` pods Running, the probe printing only `OK`.

## T1 — Automatic Spot provisioning *(done in Phase 5)*

- **Goal:** show that Karpenter creates suitable **Spot** nodes for the pods, without any predefined node group.
- **Trigger:** `make deploy`.
- **Measure:**
  - Pending → Ready delay of each NodeClaim (creation and Ready timestamps, command in the runbook);
  - type, zone and price of each node (eks-node-viewer).
- **Expected:** 2 Spot `.large` nodes, possibly of different types or zones, 3 pods each, in about one minute.
- **Capture:** `kubectl get nodeclaims -o wide`, eks-node-viewer, app page with the "SPOT" badge, EC2 console
  (*Instance lifecycle* = `spot`).

## T2 — Simulated Spot interruption (SQS: free, repeatable)

- **Principle:** put into Karpenter's SQS queue **the same message** EventBridge delivers during a real
  interruption (`EC2 Spot Instance Interruption Warning`, version `0`, source `aws.ec2`). Karpenter follows
  its real path. The only difference: Karpenter, not EC2, terminates the instance after the drain.
- **Trigger:** `make interrupt` (`./scripts/simulate-spot-interruption.sh [NODE]`), then note **t0**.
- **Timeline to record:**

  | Mark | Observed event |
  |---|---|
  | t1 | The node becomes `SchedulingDisabled` |
  | t2 | The new node is `Ready` |
  | t3 | The 6 pods are `Running` |
  | t4 | The old node is gone |

- **Observed with the default quotas (Session 1, 2026-12-05):** the replacement was a **Spot** node in both
  runs and in T3. Karpenter does not count the node being disrupted against the `spot` NodePool limit, and EC2
  accepted a third Spot instance for the ~90 s overlap. The On-Demand fallback is shown by **T5**. If EC2
  refuses the extra Spot capacity (quota or `InsufficientInstanceCapacity`), the replacement falls back to the
  **`on-demand` NodePool**, and consolidation later returns to Spot.
- Pods are evicted **one at a time** (PDB) and the probe stays at **100 %** (measured: 100 % in both runs).
- **Expected with higher quotas** (`spot` limit 6): the replacement is directly **Spot**, in another pool.
- **Evidence:**
  - `initiating delete from interruption message` in the Karpenter logs;
  - the `SpotInterrupted` event on the node;
  - the "Interruption messages received" panel (`spot_interrupted`) in Grafana;
  - the availability report.

## T3 — Real Spot interruption with AWS FIS (Paid plan)

- **Principle:** AWS FIS asks EC2 to interrupt **one** running Spot instance tagged
  `karpenter.sh/nodepool=spot` **and** `kubernetes.io/cluster/<cluster>=owned`. EC2 sends a **rebalance
  recommendation**, then the **interruption notice**, and reclaims the instance **2 minutes** later.
- **Trigger:** `make fis-interrupt`. Alternative: EC2 console → *Spot Requests* → select → *Actions* →
  *Initiate interruption*.
- **Expected:**
  - Karpenter emits an event for the rebalance recommendation, without acting.
  - On the interruption notice, it reacts as in T2.
  - The instance ends up `terminated`, either by Karpenter after the drain or by EC2 at the latest 2 minutes
    after the notice.
  - 100 % availability if the new node is Ready before the reclaim.
- **Cost:** $0.10 per action-minute, about $0.20 per experiment. FIS reports are disabled ($5 each).
  Observed: the Session 1 experiment does not appear in the Cost Explorer export for 2026-12-05 (provisional,
  cause not determined; [analysis-s2.md §11](analysis-s2.md#11-calculated-vs-aws-reported-cost-campaign)).
- **Compare T2 and T3:** delays, message types received (Grafana panel), final state of the instance.

## T4 — Brutal node loss, without notice (baseline)

- **Trigger:** `make terminate-node`. The script checks that the instance belongs to this cluster and asks
  for confirmation.
- **Expected:**
  - Karpenter receives the state-change event (`instance_terminated`) and replaces the node.
  - The node's 3 pods **die instantly**. A few requests may fail until the Service drops the dead pods.
  - Without that event handling, Kubernetes would wait for the node to become `NotReady`, plus the default
    **300 s** toleration, before recreating the pods elsewhere.
- **Conclusion to draw:** **the 2-minute notice, used by Karpenter, makes the difference.** Compare T4's
  availability with T2/T3.

## T5 — Spot limit reached: On-Demand fallback, then consolidation

1. Initial state: 2 full Spot nodes, `spot` NodePool at 4 of 4 vCPUs.
2. `kubectl -n demo scale deploy/inflate --replicas=1`. A pod requesting 1 vCPU fits no existing node, so
   Karpenter creates a node in the **`on-demand`** NodePool (`CAPACITY=on-demand` in
   `kubectl get nodeclaims -o wide`).
3. `kubectl -n demo scale deploy/inflate --replicas=0`. The On-Demand node becomes empty, and Karpenter
   **deletes** it after `consolidateAfter` (1 min).
4. Theory to explain in the report: when EC2 answers *insufficient Spot capacity*
   (`InsufficientInstanceCapacity`) or *quota exceeded* (`MaxSpotInstanceCountExceeded`), Karpenter caches
   that offering as unavailable for 3 minutes and falls back the same way.

## T6 *(optional)* — Load: HPA + Karpenter

```bash
kubectl apply -f k8s/70-hpa.yaml
kubectl -n demo scale deploy/load --replicas=4        # 4 loops calling /burn?ms=150
kubectl -n demo get hpa spot-demo -w                  # CPU > 60 %: replicas go up to 12
```

- **Expected:** new pods are Pending, and Karpenter adds an On-Demand fallback node. With the default quotas,
  some pods stay `Pending`: the **NodePool limits** act as a **cost guardrail**, which is worth explaining.
- **Stop:** `kubectl -n demo scale deploy/load --replicas=0`. After the HPA stabilisation window (~5 min),
  replicas go down and consolidation removes the extra nodes. Then restore:
  `kubectl delete -f k8s/70-hpa.yaml && kubectl -n demo scale deploy/spot-demo --replicas=6`.
- **Observed (Session 2):** as expected, with two refinements ([analysis-s2.md §7](analysis-s2.md)).
  - The HPA stopped at **11**, not 12: Pending pods count as 0 % CPU for scale-up.
  - The return took about 13 minutes after the load stopped: 6 minutes of HPA stabilisation, then a
    multi-node consolidation (Spot + On-Demand → 1 Spot) about 5 minutes later. Budget about 15 minutes for
    the return, not 8.

## Optional comparison: EKS managed Spot node group (no Karpenter)

This answers "and without Karpenter?". It is also the fallback when EC2 Fleet is unavailable (e.g. AWS
Academy Learner Lab). EKS builds an Auto Scaling Group with **capacity-optimized** allocation and **Capacity
Rebalancing**, but the instance list is **fixed** and scaling needs Cluster Autoscaler or a manual command.

```bash
kubectl -n demo scale deploy/spot-demo --replicas=3     # frees Spot quota (shared with Karpenter)
envsubst '${CLUSTER_NAME} ${AWS_DEFAULT_REGION}' < cluster/nodegroup-spot-mng.yaml > /tmp/ng.yaml
eksctl create nodegroup -f /tmp/ng.yaml
kubectl get nodes -L eks.amazonaws.com/capacityType,eks.amazonaws.com/nodegroup
kubectl -n demo create deployment mng-test --image=public.ecr.aws/docker/library/nginx:stable --replicas=2
kubectl -n demo patch deployment mng-test -p '{"spec":{"template":{"spec":{"nodeSelector":{"workload":"apps-mng"}}}}}'
# Interrupt: EC2 console > Spot Requests > instance of spot-mng > Actions > Initiate interruption
# Compare: replacement delay, drain behaviour, instance choice (fixed list vs computed)
kubectl -n demo delete deployment mng-test
eksctl delete nodegroup --cluster "$CLUSTER_NAME" --name spot-mng --wait
kubectl -n demo scale deploy/spot-demo --replicas=6
```
