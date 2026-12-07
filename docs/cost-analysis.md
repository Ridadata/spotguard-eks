# Cost analysis

## 1. Cost model

C_total = C_EKS + C_system node + Σ C_Spot nodes + C_On-Demand fallback + C_public IPv4 + C_EBS
(+ C_load balancer + C_FIS + C_data transfer)

| Item (us-east-1) | Assumption | $/hour |
|---|---|---|
| EKS control plane | standard support, fixed | 0.100 |
| System node | t3.large On-Demand at $0.0832/h | 0.083 |
| 2 Spot application nodes | about $0.035/h each (c/m/r `.large`; measure with `make costs`) | ≈ 0.070 |
| Public IPv4 addresses | 3 × $0.005 | 0.015 |
| EBS gp3 volumes | 30 + 2 × 20 GB ≈ 70 GB at $0.08/GB-month | ≈ 0.008 |
| **Total** | | **≈ 0.28** |
| *Same cluster, application nodes On-Demand* | 2 × $0.085–0.096/h | ≈ 0.38–0.40 |

- **Per session:** ~3 h running + ~40 min create/delete ≈ **$1**. Whole project (5–6 sessions) ≈ **$4–6**, an estimate.
- **Fixed costs** (EKS control plane, system node) weigh a lot on a small cluster. The Spot saving applies
  to the **application nodes**, about 60 %, and becomes decisive as the node count grows (see the projection).
- **What Spot does not reduce:** the EKS control plane, EBS, public IPv4, data transfer, and a NAT gateway
  (avoided here).

### Demonstration budget (estimate, to compare with Cost Explorer at the end)

| Session | Cluster time | Content | Estimate | Actual, CALCULATED | Actual, AWS-reported (before credits) |
|---|---|---|---|---|---|
| S0 | 0 | `make tf-apply`: ECR + FIS template and role (ECR storage ≈ $0.01/month) | ≈ $0 | ≈ $0 | – (2026-12-04, not read) |
| S1 | ~4 h + 0.6 h create/delete | T1, T2 ×2, T4, T5, captures | ≈ $1.30 | 1 h 23 min, T1–T5 incl. T3 (FIS): ≈ $0.37 | **$0.25** (2026-12-05) |
| S2 | ~3 h + 0.6 h | T3 ×2 (FIS ≈ $0.20–0.30 each, no paid reports), T6, `make costs` | ≈ $1.50 | 1 h 44 min, T1, T2 run 3, T5, T6: ≈ $0.37 | **$0.37** (2026-12-06) |
| S3 | ~3 h + 0.6 h | Final demonstration / recording | ≈ $1.00 | optional ([sessions.md](sessions.md)) | – |
| S4 | 0 | `make cleanup-all`; Cost Explorer ≥ 24 h later | $0 | – | – |
| **Total** | ~10 h running | | **≈ $4** (range $3.5–6; +$1 per rehearsal) | **≈ $0.74** | **$0.62**, all covered by credits ($0.00 net) |

The estimates were made before the sessions were optimised. The calculated column comes from
[analysis-s1.md §5](analysis-s1.md) and [analysis-s2.md §8](analysis-s2.md); the AWS-reported column from Cost
Explorer (§4). Both are kept: they are different data classes.

- Creation and deletion phases cost ≈ $0.19/h (control plane + system node only).
- Not created at all: NAT gateway, load balancer, CloudWatch Logs, persistent volumes, FIS experiment reports
  ($5 each). The Cost Explorer **API** ($0.01 per request) is not used; its console is free.
- **Main risk:** a forgotten cluster (≈ +$4 per night, ≈ +$49 per week). Budgets only alert, with a delay;
  the hard caps are the vCPU quotas and the NodePool limits, and the real protection is `make cleanup` +
  `make leftovers` at the end of every session.

## 2. Measured Spot and On-Demand prices: `scripts/cost_analysis.py`

```bash
# once; pinned versions (the tested environment) in docs/setup.md §1
python3 -m venv ~/.venvs/spot && ~/.venvs/spot/bin/pip install boto3==1.44.18 matplotlib==3.11.2
make costs PY=~/.venvs/spot/bin/python
# outputs: results/prices.csv, results/projection.csv, results/spot_vs_ondemand.png
```

The script:

- reads `DescribeSpotPriceHistory` (the price currently in effect in each zone) and the **AWS Price List**
  API (On-Demand prices);
- computes the saving per type;
- projects the monthly cost of a 10-node cluster: 100 % On-Demand, 100 % Spot, and mixed (30 % On-Demand
  as a guaranteed base, 70 % Spot).

It only makes read-only calls and refuses root credentials or the wrong account. If the Price List API is
denied, pass the On-Demand prices manually: `--od-prices c6i.large=0.085,m6i.large=0.096,...`.

## 3. Live cluster cost

- **Grafana**, "SpotGuard" dashboard: *Karpenter node cost ($/h)*, *Same capacity at On-Demand price ($/h)* and
  *Savings (%)*. They are computed from Karpenter's
  `karpenter_cloudprovider_instance_type_offering_price_estimate` metric joined with the node labels exported
  by kube-state-metrics.
- **eks-node-viewer:** hourly price per node and projected monthly total.

## 4. Real billed cost

- **Billing → Cost allocation tags:** activate `project` (account owner, as root, after the first
  `make tf-apply`). It is set by eksctl, Karpenter, Terraform, the Karpenter CloudFormation stack and FIS
  experiments, but only shows up about 24 h after activation.
- **Cost Explorer:** group by *Purchase option* (Spot / On-Demand) and by *Service*, filtered on
  `project = spotguard`. Data arrives with about 24 h delay, so capture it **at the end of the project**.
  Auto-assigned public IPv4 addresses and data transfer cannot be tagged; they appear account-wide.

### Result (read on 2026-12-07)

| Day (UTC) | Session | AWS-reported, before credits | Calculated |
|---|---|---|---|
| 2026-12-05 | S1 | **$0.25** (0.2472) | ≈ $0.37 |
| 2026-12-06 | S2 | **$0.37** (0.3701) | ≈ $0.37 |
| **Total** | | **$0.62**; promotional credits $0.62 → **$0.00 net** | ≈ $0.74 |

- **By service** (both days): EC2-Instances $0.31, EKS $0.26, VPC $0.03, EC2-Other $0.02, every other service
  $0.00 at the displayed precision. Export: [data/campaign/billing/](data/campaign/billing/); screenshots `13` and
  `14` in [figures/campaign/screenshots/](figures/campaign/screenshots/).
- **Caveats:**
  - **account-level:** daily, by service, **not filtered on the project tag**;
  - **rounded** (cents in the console);
  - **provisional:** the days are marked `*`, and the month is open until the invoice.

  The purchase-option split (Spot vs On-Demand) was not read.
- **Calculated vs AWS-reported:** $0.12 lower than calculated, all on 2026-12-05:
  - no FIS line in the bill: −$0.10, cause not determined;
  - billed EKS hours that match the control plane's life rather than our eksctl window: −$0.017;
  - rounding: −$0.006.

  Details: [analysis-s2.md §11](analysis-s2.md#11-calculated-vs-aws-reported-cost-campaign), figure
  [c3](figures/campaign/c3-cost-calculated-vs-aws-reported.png).

## 5. Interruption risk (to weigh against the saving)

- **Spot Instance Advisor** (<https://aws.amazon.com/ec2/spot/instance-advisor/>): historical interruption
  frequency per type (< 5 %, 5–10 %, ...).
- **Spot placement score** (1–10, probability of getting the capacity), a read-only call:

  ```bash
  aws ec2 get-spot-placement-scores --region us-east-1 --region-names us-east-1 --single-availability-zone \
    --target-capacity 2 --instance-types c5.large c6i.large c6a.large m5.large m6i.large m6a.large r6i.large
  ```

## 6. Discussion points for the report

- **Cost of resilience:** an On-Demand system node, extra replicas and fallback capacity. This small premium buys availability.
- **Production mix:** Savings Plans or Reserved Instances for the stable base, **Spot** for the rest and the
  peaks, On-Demand as the fallback.
- **When not to use Spot:** single-instance databases, long non-restartable jobs, critical controllers,
  applications that cannot stop cleanly in under 2 minutes.

📸 `results/spot_vs_ondemand.png`, the projection table, Grafana cost panels, eks-node-viewer, Cost Explorer
(screenshots `13`, `14` in [figures/campaign/screenshots/](figures/campaign/screenshots/)).
