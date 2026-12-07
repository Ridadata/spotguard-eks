# Architecture

## 1. Overview

![SpotGuard AWS architecture](images/spotguard-architecture.png)

The figure is the presentation view. The Mermaid diagram below is the exact flow: the Karpenter
CloudFormation stack (IAM roles, SQS, EventBridge) is deployed by `make cluster`, not by Terraform, and
interruption notices go EC2 → EventBridge → SQS → the Karpenter controller on the system node.

```mermaid
flowchart TB
  dev["Workstation (WSL2, Linux or macOS)<br/>AWS CLI · eksctl · kubectl · Helm · Terraform · Docker"]
  gh["GitHub<br/>code + GitHub Actions CI"]
  dev <--> gh

  subgraph aws["AWS account — us-east-1"]
    tf["Terraform<br/>ECR · Budgets · FIS template"]
    cfn["CloudFormation (Karpenter)<br/>IAM roles · SQS queue · EventBridge rules"]
    ec2api["EC2 CreateFleet API<br/>price-capacity-optimized"]
    ecr["Amazon ECR<br/>spot-demo image"]
    eb["EventBridge"] -->|"interruption · rebalance · state change"| sqs["SQS queue"]

    subgraph vpc["eksctl VPC — 2 zones, public subnets, no NAT gateway"]
      subgraph eks["EKS 1.36 cluster — control plane managed by AWS"]
        subgraph sys["On-Demand system group — 1 × t3.large"]
          karp["Karpenter"]
          mon["Prometheus + Grafana"]
          probe["Probe (~2 req/s)"]
        end
        subgraph spot["NodePool spot — weight 100 — limit 4 vCPU"]
          s1["Spot node .large<br/>3 spot-demo pods"]
          s2["Spot node .large<br/>3 spot-demo pods"]
        end
        subgraph od["NodePool on-demand — fallback, weight 10 — limit 2 vCPU"]
          o1["On-Demand node<br/>only when needed"]
        end
      end
    end
  end

  dev --> tf
  dev --> cfn
  dev -->|"eksctl · helm · kubectl"| karp
  dev -->|"docker push"| ecr
  sqs --> karp
  karp --> ec2api
  ec2api --> s1
  ec2api --> s2
  ec2api -.-> o1
  ecr -.->|"pull"| s1
  probe --> s1
  probe --> s2
  mon -.->|"scrape"| karp
```

## 2. Handling a Spot interruption

```mermaid
sequenceDiagram
  autonumber
  participant EC2 as Amazon EC2 (Spot)
  participant EB as EventBridge
  participant Q as SQS queue
  participant K as Karpenter
  participant N as Interrupted Spot node
  participant R as Replacement node
  participant S as spot-demo Service
  EC2->>EB: Interruption notice (2 minutes before the reclaim)
  EB->>Q: "EC2 Spot Instance Interruption Warning" message
  Q->>K: Message received
  K->>K: Pool (type, zone) marked unavailable
  K->>N: Taint karpenter.sh/disrupted NoSchedule (no new pods, no cordon)
  par Early replacement
    K->>EC2: CreateFleet (another Spot pool, else On-Demand)
    EC2-->>R: Instance launched, node Ready (~1 minute)
  and Drain that respects the PDB
    K->>N: Evictions one at a time (maxUnavailable = 1)
    N->>S: preStop 5 s, then readiness 503: the pod leaves the Service
  end
  S->>R: Pods recreated and Ready on the new node
  EC2->>N: Instance reclaimed
  Note over S: The probe measures availability (target 100 %)
```

> Both diagrams are Mermaid: GitHub renders them directly. For the report and slides, export them as PNG
> or SVG from <https://mermaid.live>.

## 3. Components and placement

| Component | Runs on | Why |
|---|---|---|
| EKS control plane | AWS-managed | Highly available, no node to manage |
| Karpenter controller | System node (On-Demand) | Must survive the interruptions it handles; Karpenter's chart refuses nodes it manages |
| Prometheus, Grafana, kube-state-metrics | System node (`nodeSelector: role=system`) | An interruption must not wipe the metrics that measure it (no persistent storage) |
| Availability probe | System node | Measures from a node that is never interrupted |
| `spot-demo` (6 replicas) | Karpenter nodes (`nodeSelector: workload=apps`) | Spot first, On-Demand fallback |
| `inflate` (test T5) | Karpenter nodes | Forces the Spot limit to be exceeded |
| `load` (test T6) | System node | Generates CPU load on the app without consuming Spot capacity |

## 4. Design decisions

| Decision | Choice | Alternatives | Rationale |
|---|---|---|---|
| Kubernetes platform | Amazon EKS | kubeadm or k3s on EC2 | Managed, highly available control plane, IAM and Spot integration. Fixed cost: $0.10/h |
| Cluster creation | eksctl (declarative YAML) | Terraform EKS module, console | Official EKS tool, required by the brief, one command |
| Spot nodes | Karpenter 1.15 | Spot MNG + Cluster Autoscaler; ASG + NTH | Fast provisioning without fixed groups, automatic diversification, native interruption handling, consolidation |
| Fallback | Second On-Demand NodePool, weight 10 | A single `spot + on-demand` NodePool | Explicit fallback, separate vCPU limit (quotas), easy to demonstrate |
| System node | 1 × t3.large On-Demand | Fargate, 2 nodes | Critical components are never interrupted; fits in a 5-vCPU quota |
| Network | eksctl VPC without NAT gateway, nodes in public subnets | NAT gateway + private subnets | Saves the hourly NAT + per-GB charges. Production: private subnets |
| Region | us-east-1 | eu-west-3 (Paris) | Lowest prices, most Spot pools; latency does not matter for the demo |
| Image registry | Amazon ECR (Terraform) | Docker Hub, GHCR | IAM access (no secret), no pull rate limit |
| Monitoring | kube-prometheus-stack (Helm) | CloudWatch Container Insights, Amazon Managed Prometheus | Open source, required by the brief, free apart from resources |
| IaC outside the cluster | Terraform | CloudFormation | Required by the brief; ECR, budgets and FIS outlive each cluster session |
| Interruption tests | AWS FIS + SQS injection | Waiting for a real interruption | FIS = real end-to-end test; SQS = free, instant, repeatable |
| Scheduling | `kubeSchedulerConfig: MostAllocated` | Default `LeastAllocated` | Packs pods like Karpenter's bin-packing and consolidation |
| Node size | `instance-cpu: 2` only | Allow larger sizes | Small blast radius: at most 3 replicas lost per interruption |

## 5. Sizing against the default quotas

| Item | vCPU | Quota impact (default 5) |
|---|---|---|
| System node t3.large (On-Demand) | 2 | On-Demand: 2 |
| `on-demand` NodePool (fallback) limit | 2 | On-Demand: 2 + 2 = **4 ≤ 5** |
| `spot` NodePool limit (2 × `.large`) | 4 | Spot: **4 ≤ 5** |
| Application: 6 pods × 500m CPU | 3 | A `.large` node (≈ 1.8 vCPU free) fits **3 pods**, hence exactly **2 Spot nodes** |

**Observed (Sessions 1 and 2):** with the default limits, the replacement was a **Spot** node in all five
interruptions with a notice (T2 ×3, T3, R1). Karpenter does not count a node that is being deleted against the
`spot` limit, so the interrupted node's 2 vCPU are available to its replacement
([analysis-s1.md §4](analysis-s1.md)), and EC2 accepted the extra Spot instance for the ~90 s overlap. The
**On-Demand fallback** was used when the `spot` limit was really full: T5 (`inflate`) and the T6 scale-out
([analysis-s2.md §6–7](analysis-s2.md)). It would also be used if EC2 refused the Spot capacity (quota or
`InsufficientInstanceCapacity`). Consolidation then returned to Spot every time.

With **higher quotas** (≥ 8 Spot vCPUs), the `spot` limit can be raised to 6, which leaves room for a Spot
scale-out before the On-Demand fallback is needed. Keep `instance-cpu: ["2"]`: bigger nodes would put more
replicas behind one interruption.
Always keep limits below the quotas. Quotas are the only hard cap, because NodePool limits are checked
asynchronously and can be overshot during a fast scale-out.

## 6. Network and security posture

- Nodes run in **public subnets** with public IPv4 addresses (no NAT gateway, to save cost). The
  security groups created by eksctl allow **no inbound traffic from the internet**, there is no SSH key, and
  IMDSv2 is enforced.
- The EKS API endpoint is public but requires IAM authentication. Option: restrict it with
  `vpc.publicAccessCIDRs` during sessions.
- The app runs as non-root with a read-only root filesystem, no capabilities and the `RuntimeDefault`
  seccomp profile. Its RBAC is limited to `get nodes`.
- Karpenter's IAM policies are scoped by cluster tags (official templates). The FIS role can only send
  Spot interruptions to instances tagged as this cluster's Spot nodes.
- In production you would use private subnets with VPC endpoints or a NAT gateway, and a restricted API endpoint.
