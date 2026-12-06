# Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `source ./env.sh` → `does not match EXPECTED_ACCOUNT_ID` | Wrong profile/account, or `env.local.sh` missing | `make env-local` (once), check `AWS_PROFILE` and `aws sts get-caller-identity` |
| `source ./env.sh` → `profile 'ensah' is not usable` | The `aws login` session expired (12 h), or the profiles are not set up | `aws login --profile ensah-login --remote`; check `~/.aws/config` against [setup.md §2.3](setup.md) |
| `aws login`: the browser does not open (WSL) | No browser inside WSL | Use `aws login --profile ensah-login --remote`: open the URL in Windows, paste the code back |
| `aws login`: `AccessDenied` on `signin:AuthorizeOAuth2Access` / `CreateOAuth2Token` | `SignInLocalDevelopmentAccess` missing | Attach it to the `spotguard-operators` group ([setup.md §2.2](setup.md)) |
| Terraform or eksctl: `no valid credential sources` / `failed to refresh cached credentials` while the AWS CLI works | The tool uses the login profile directly: the Go SDK v2 does not support `aws login` | Use `AWS_PROFILE=ensah` (the `credential_process` profile), never `ensah-login` |
| `credential_process` errors (`exit status 255`) | Login session expired | `aws login --profile ensah-login --remote`, then rerun |
| `AccessDenied` on an AWS call during a session | The operator policy does not cover that action or name, or the guardrail blocks it (region ≠ us-east-1, purchase) | `make account-check` (IAM simulation); extend `iam/spotguard-operator-policy.json` and update the policy in the console |
| A script stops with `kubectl context '…' is not cluster …` | kubectl points to another cluster | `aws eks update-kubeconfig --name $CLUSTER_NAME` |
| `UnauthorizedOperation … explicit deny … service control policy` on a Spot launch or `CreateFleet` | The account was created with the **"new AWS experience"** sign-up: its managed SCPs deny Spot and `CreateFleet` on the Free **and** the Paid plan | Use a standalone account ("Sign up for AWS (advanced)"), or activate advanced features (irreversible) and edit the SCPs ([setup.md §2.1](setup.md)) |
| `make account-check` → plan `FREE` | The account is still on the Free plan (no AWS FIS, restricted services) | The account owner upgrades to the Paid plan in *Billing → Free Tier* (irreversible), then reruns the check |
| Dry run → `PendingVerification` | New account still being verified by AWS | Wait (minutes to hours), then rerun `make account-check` |
| Karpenter logs: `MaxSpotInstanceCountExceeded` or `VcpuLimitExceeded` | Spot or On-Demand quota reached | Expected with the default quotas: Karpenter falls back. Otherwise lower the limits or request a quota increase |
| Pods `Pending` + `all available instance types exceed limits for nodepool` (or similar) | NodePool `limits.cpu` reached | Intended guardrail. Raise `limits.cpu` only if the quota allows it |
| Pods `Pending` and no NodeClaim created | Wrong `nodeSelector`, EC2NodeClass not ready, constraints too strict | `kubectl describe pod`, `kubectl get ec2nodeclass default -o yaml` (conditions), Karpenter logs |
| NodeClaim launched but the node never becomes `Ready` | Node in a **private** subnet without NAT | Check `.status.subnets` of the EC2NodeClass (public only) and `associatePublicIPAddress: true` |
| `ImagePullBackOff` + `exec format error` / `no match for platform` | arm64 image (Apple Silicon Mac) | Rebuild with `--platform linux/amd64` and push again (`make image`) |
| `ImagePullBackOff`: image not found or access denied | Wrong ECR URL, tag or region | `aws ecr list-images --repository-name spotguard/spot-demo` |
| `error: You must be logged in to the server (Unauthorized)` | Wrong IAM identity or missing kubeconfig | `aws sts get-caller-identity`, `aws eks update-kubeconfig --name $CLUSTER_NAME`, access entry for the partner ([setup.md](setup.md)) |
| `make monitoring`: `failed pre-install: Delete … kps-kube-prometheus-stack-admission … http2: client connection lost` | Transient connection loss to the EKS API server during the chart's pre-install hook (seen once, Session 2) | Rerun `make monitoring` (the script uses `helm upgrade --install`, so a rerun is safe) |
| `helm`: 403 pulling `oci://public.ecr.aws/karpenter/karpenter` | Stale Docker/Helm session on public.ecr.aws | `helm registry logout public.ecr.aws` (already in the script) |
| `make image`: `Docker daemon not reachable` | Docker Desktop stopped or no WSL integration | Start Docker Desktop; enable WSL integration for Ubuntu |
| `make image` (WSL): `error saving credentials … The stub received bad data` | Docker Desktop's Windows credential store rejects the large ECR login token | Run with a temporary config without credential store, deleted afterwards: `export DOCKER_CONFIG=$(mktemp -d) && echo '{}' > $DOCKER_CONFIG/config.json && make image; rm -rf $DOCKER_CONFIG` |
| eksctl: *AlreadyExistsException* (CloudFormation stack) | Leftovers from a previous attempt | `make cleanup`, then retry |
| eksctl: zone without capacity | Temporary capacity shortage | Retry. eksctl already avoids zone `use1-az3` |
| `Karpenter-…` stack deletion fails | Instance profile still attached to the node role (Karpenter creates it under `/karpenter/us-east-1/spotguard/`), or a policy is still attached | `make cleanup` removes leftover instance profiles before deleting the stack; otherwise delete the profile in IAM, then the stack. `AccessDenied` here means the operator policy lacks a teardown permission: `make account-check` simulates them |
| `make cleanup` ends with ❌ | Something is still running | Read the listed items; rerun `make cleanup` or delete them in the console; then `make leftovers` |
| Empty cost panels in Grafana | Node labels not exported, or Karpenter not scraped | Prometheus → *Status → Targets* (`karpenter` UP); query `kube_node_labels` (must show `label_karpenter_sh_capacity_type`) |
| No budget alert received | Budgets refresh a few times a day; or the budget includes credits (net cost stays $0) | Wait. Exclude credits: *Filters → Charge type → exclude Credit* (older budgets: *Advanced options → untick Credits*); check the e-mail recipients |
| `make account-check` → `no budget excludes credits` | Every budget measures the cost after credits (default) | Edit one budget as above, then rerun the check |
| `terraform plan` wants to create `spotguard-tf-account` although a budget exists in the console | `enable_account_budget = true` in `terraform.tfvars` | Set it back to `false` (the default): no duplicate budgets |
| `make tf-plan` → `run 'source ./env.sh' first (account guard)` | `TF_VAR_expected_account_id` not exported | `source ./env.sh` in the same terminal |
| `make account-check` → `profile ensah still has static access keys` | Old `aws configure` keys in `~/.aws/credentials` override `credential_process` | Delete the `[ensah]` section of `~/.aws/credentials`, deactivate the keys in IAM, `./scripts/init-env-local.sh --force` |
| Karpenter stack `CREATE_FAILED`: `AccessDenied` on `events:PutRule` | CloudFormation shortened a rule name that no longer starts with `Karpenter-spotguard` | Widen `KarpenterEventRules` in `iam/spotguard-operator-policy.json` (e.g. `rule/Karpenter-*`), update the policy, `make cleanup`, retry. Nothing is billed yet at this point |
| `make interrupt` has no effect | Wrong SQS queue, or Karpenter without `interruptionQueue` | `aws sqs get-queue-url --queue-name $CLUSTER_NAME`; check the Karpenter Helm values |
| The cluster does not delete (VPC dependencies) | A load balancer or nodes still present | `make cleanup` handles them; otherwise delete the `LoadBalancer` Services and NodePools, then rerun |
| `pip install` fails with `externally-managed-environment` | Ubuntu 24.04 (PEP 668) | Use the venv: `python3 -m venv ~/.venvs/spot` |
| Scripts fail with `$'\r': command not found` | CRLF line endings (edited on Windows) | The repo enforces LF (`.gitattributes`); re-checkout, or `dos2unix` the file |

> **AWS Academy Learner Lab.** If a Learner Lab is used instead of a personal account, IAM role creation is
> restricted (use `LabRole`), and according to the lab documentation **EC2 Fleet** is not supported, so
> Karpenter cannot work. Check the lab's "Service usage and other restrictions" page and use the **managed
> Spot node group** variant in [testing.md](testing.md), if Spot is allowed there.
