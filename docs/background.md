# Background: Spot Instances, EKS and Karpenter

This chapter is the conceptual basis of the project. It feeds the "context and state of the art"
chapter of the report and the answers to the defense questions.

## 1. Amazon EC2 Spot Instances

- **Principle.** A Spot Instance uses **spare EC2 capacity**, at up to **90 %** off the On-Demand
  price. The price moves slowly with supply and demand; there is no bidding any more.
- **Trade-off.** EC2 can **reclaim** the instance when it needs the capacity back. The workload gets an
  **interruption notice 2 minutes before**, through the instance metadata and an EventBridge event
  (`EC2 Spot Instance Interruption Warning`).
- **Rebalance recommendation.** An earlier signal meaning **elevated risk** of interruption. It does not
  always arrive before the 2-minute notice; it can arrive at the same time.
- **Spot pool.** A pool is an (instance type, Availability Zone) pair, with its own capacity and price.
  **Diversifying** types and zones lowers the risk of interruption and of insufficient capacity.
- **Allocation strategies.**
  - `capacity-optimized`: picks the deepest pools. Used by EKS managed node groups.
  - `price-capacity-optimized`: picks pools that are both cheap **and** rarely interrupted. Used by Karpenter.
- **Quotas.** Expressed in **vCPUs** per Region: `L-34B43A08` for standard Spot, `L-1216C47A` for standard
  On-Demand. New accounts often start at **5 vCPUs**; AWS adjusts them with usage.
- **Good fit.** Stateless, fault-tolerant, replicated workloads, without long non-restartable jobs. A single
  database instance or a critical controller does **not** belong on Spot.

## 2. Amazon EKS and the components used

- **Managed control plane** (API server, etcd): highly available, billed **$0.10/hour** in standard
  support. This cost is **fixed**: Spot does not reduce it.
- **Managed node group (MNG):** an Auto Scaling Group managed by EKS. Used here for one **On-Demand**
  "system" node that hosts Karpenter, CoreDNS, Prometheus/Grafana and the probe.
- **EKS Pod Identity:** gives the Karpenter pod an IAM role without any access key.
- **Add-ons:** VPC CNI, CoreDNS, kube-proxy, `eks-pod-identity-agent` and `metrics-server` (community add-on,
  required by the HPA).

## 3. Karpenter

Karpenter is an open-source node autoscaler. Instead of resizing predefined groups, it **watches Pending
pods**, computes the instances that fit them and launches them directly with the EC2 `CreateFleet` API.

| Object | Role |
|---|---|
| `EC2NodeClass` | **How** to launch: AMI, IAM role, subnets, security groups, disk, tags |
| `NodePool` | **What** to launch: constraints (Spot/On-Demand, families, sizes), vCPU limits, weight, consolidation |
| `NodeClaim` | One instance requested by Karpenter, bound to a Kubernetes node |

Key mechanisms for this project:

- **Capacity priority.** When a NodePool allows several capacity types, Karpenter prefers *reserved*, then
  *spot*, then *on-demand*. If EC2 reports insufficient capacity, the offering is cached as unavailable for
  **3 minutes** and Karpenter **falls back** to the next option.
- **NodePool weights.** The `spot` NodePool (weight 100) is tried before `on-demand` (weight 10). The second
  one is the **fallback** when the first is out of capacity or has reached its **vCPU limit**.
- **Interruption handling.** An **SQS queue** fed by **EventBridge** rules (Spot interruption warnings,
  AWS Health events, instance state changes, rebalance recommendations). On a Spot warning, Karpenter
  **taints and drains the node and launches a replacement in parallel**. It also marks the interrupted pool
  as unavailable, so it does not relaunch in the same place.
  - For a rebalance recommendation, Karpenter **only emits an event**; it does not drain the node. The AWS
    Node Termination Handler can, at the cost of more node replacements.
- **Consolidation** (`WhenEmptyOrUnderutilized`). Karpenter removes empty nodes and replaces a node with a
  **cheaper** one when possible, e.g. an On-Demand fallback node with a Spot node once Spot capacity is back.
  - "Spot to cheaper Spot" replacement is a feature gate (`spotToSpotConsolidation`), off by default, and
    needs at least 15 candidate instance types.

## 4. Possible approaches (comparison)

| Criterion | Spot MNG + Cluster Autoscaler | Self-managed ASG + Node Termination Handler | **Karpenter (chosen)** | EKS Auto Mode |
|---|---|---|---|---|
| Instance choice | Fixed list per group | Fixed list (launch template) | Computed per pod among dozens of types | Managed by AWS (built-in Karpenter) |
| Interruption handling | ASG Capacity Rebalancing | NTH (IMDS or SQS queue) | Native SQS queue, early replacement | Native |
| Node startup | Several minutes (ASG) | Several minutes | About one minute | About one minute |
| On-Demand fallback | Separate On-Demand group | Mixed instances policy | Automatic (priority + weights) | Automatic |
| Cost optimisation | Low | Low | Consolidation, price-capacity-optimized | Consolidation |
| Complexity / cost | Simple | High | Medium (IAM, SQS) | Simple, but a per-instance management fee |

## 5. Interruption-tolerance mechanisms implemented

| Layer | Mechanism | Where |
|---|---|---|
| Infrastructure | Diversification: c/m/r families, generation ≥ 5, several zones | `karpenter/nodepools.yaml` |
| Infrastructure | Automatic On-Demand fallback (weight 10), then back to Spot (consolidation) | `karpenter/nodepools.yaml` |
| Infrastructure | Critical components (Karpenter, monitoring, probe) on an On-Demand node | `cluster/cluster.yaml`, `monitoring/kps-values.yaml` |
| Cluster | Interruption notices (EventBridge → SQS → Karpenter), early drain, parallel replacement | Karpenter CloudFormation stack, `settings.interruptionQueue` |
| Application | 6 stateless replicas on ≥ 2 nodes, spread across zones | `k8s/20-deployment.yaml` |
| Application | PodDisruptionBudget (`maxUnavailable: 1`) | `k8s/40-pdb.yaml` |
| Application | Graceful shutdown: `preStop` 5 s, readiness 503 while draining, 30 s grace period (< 120 s) | `k8s/20-deployment.yaml`, `app/app.py` |
| Application | Readiness and liveness probes | `k8s/20-deployment.yaml` |
| Validation | Availability probe (≈ 2 req/s), AWS FIS experiment, SQS simulation | `k8s/60-prober.yaml`, `scripts/` |
