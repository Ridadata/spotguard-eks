# Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `source ./env.sh` → `does not match EXPECTED_ACCOUNT_ID` | Wrong profile/account, or `env.local.sh` missing | Check `AWS_PROFILE`, `aws sts get-caller-identity`, and `env.local.sh` |
| `source ./env.sh` → `profile 'ensah' is not usable` | No credentials, expired MFA session | `aws configure --profile ensah`, or refresh the MFA session (see [setup.md](setup.md)) |
| A script stops with `kubectl context '…' is not cluster …` | kubectl points to another cluster | `aws eks update-kubeconfig --name $CLUSTER_NAME` |
| `UnauthorizedOperation … explicit deny … service control policy` on a Spot launch or `CreateFleet` | Free-plan account (Free Tier SCP) | The owner switches to the **Paid plan**, then run `./scripts/00-check-account.sh` again |
| Karpenter logs: `MaxSpotInstanceCountExceeded` or `VcpuLimitExceeded` | Spot or On-Demand quota reached | Expected with the default quotas: Karpenter falls back. Otherwise lower the limits or request a quota increase |
| Pods `Pending` + `all available instance types exceed limits for nodepool` (or similar) | NodePool `limits.cpu` reached | Intended guardrail. Raise `limits.cpu` only if the quota allows it |
| Pods `Pending` and no NodeClaim created | Wrong `nodeSelector`, EC2NodeClass not ready, constraints too strict | `kubectl describe pod`, `kubectl get ec2nodeclass default -o yaml` (conditions), Karpenter logs |
| NodeClaim launched but the node never becomes `Ready` | Node in a **private** subnet without NAT | Check `.status.subnets` of the EC2NodeClass (public only) and `associatePublicIPAddress: true` |
| `ImagePullBackOff` + `exec format error` / `no match for platform` | arm64 image (Apple Silicon Mac) | Rebuild with `--platform linux/amd64` and push again (`make image`) |
| `ImagePullBackOff`: image not found or access denied | Wrong ECR URL, tag or region | `aws ecr list-images --repository-name spot-k8s-ensah/spot-demo` |
| `error: You must be logged in to the server (Unauthorized)` | Wrong IAM identity or missing kubeconfig | `aws sts get-caller-identity`, `aws eks update-kubeconfig --name $CLUSTER_NAME`, access entry for the partner ([setup.md](setup.md)) |
| `helm`: 403 pulling `oci://public.ecr.aws/karpenter/karpenter` | Stale Docker/Helm session on public.ecr.aws | `helm registry logout public.ecr.aws` (already in the script) |
| `make image`: `Docker daemon not reachable` | Docker Desktop stopped or no WSL integration | Start Docker Desktop; enable WSL integration for Ubuntu |
| eksctl: *AlreadyExistsException* (CloudFormation stack) | Leftovers from a previous attempt | `make cleanup`, then retry |
| eksctl: zone without capacity | Temporary capacity shortage | Retry. eksctl already avoids zone `use1-az3` |
| `Karpenter-…` stack deletion fails | Instance profile still attached to the node role | `make cleanup` removes leftover instance profiles before deleting the stack; otherwise delete the profile in IAM, then the stack |
| `make cleanup` ends with ❌ | Something is still running | Read the listed items; rerun `make cleanup` or delete them in the console; then `make leftovers` |
| Empty cost panels in Grafana | Node labels not exported, or Karpenter not scraped | Prometheus → *Status → Targets* (`karpenter` UP); query `kube_node_labels` (must show `label_karpenter_sh_capacity_type`) |
| No budget alert received | Budgets refresh a few times a day; or credits included | Wait. Check `include_credit = false` and both addresses in `alert_emails` |
| `make interrupt` has no effect | Wrong SQS queue, or Karpenter without `interruptionQueue` | `aws sqs get-queue-url --queue-name $CLUSTER_NAME`; check the Karpenter Helm values |
| The cluster does not delete (VPC dependencies) | A load balancer or nodes still present | `make cleanup` handles them; otherwise delete the `LoadBalancer` Services and NodePools, then rerun |
| `pip install` fails with `externally-managed-environment` | Ubuntu 24.04 (PEP 668) | Use the venv: `python3 -m venv ~/.venvs/spot` |
| Scripts fail with `$'\r': command not found` | CRLF line endings (edited on Windows) | The repo enforces LF (`.gitattributes`); re-checkout, or `dos2unix` the file |

> **AWS Academy Learner Lab.** If a Learner Lab is used instead of a personal account, IAM role creation is
> restricted (use `LabRole`), and according to the lab documentation **EC2 Fleet** is not supported, so
> Karpenter cannot work. Check the lab's "Service usage and other restrictions" page and use the **managed
> Spot node group** variant in [testing.md](testing.md), if Spot is allowed there.
