# Audit and delivery plan (pre-AWS)

> [!NOTE]
> **Historical document (2026-11-30 to 2026-12-04), kept as written.** It records the state before any AWS
> session, so its ⏳ items ("measurements pending", open blockers, reviews pending) are no longer current. The
> sessions, results and costs are in [RESULTS.md](RESULTS.md), [analysis-s1.md](analysis-s1.md) and
> [analysis-s2.md](analysis-s2.md); the current status is in the [README](../README.md) and
> [deliverables.md](deliverables.md). Final release: `v1.0.0` (2026-12-07).

| | |
|---|---|
| **Project** | SpotGuard (`Ridadata/spotguard-eks`): renamed from `spot-k8s-ensah` on 2026-12-01. Cluster `spotguard`, tag `project=spotguard` |
| **Team** | Rida ADERKANE · Mohamed Amine EL ABIDI |
| **Supervisor** | Pr. H. ROUTAIB |
| **Audit date** | 2026-11-30 |
| **Fixes applied** | 2026-12-01, branch `feat/pre-aws-baseline` |
| **Audited baseline** | `07995e1` (initial skeleton: the original French guide plus the project files) |
| **Constraint** | Since 2026-12-03, all AWS work happens in **Rida's personal AWS account** (Free Tier credits first, then his card; target $5–10, ceiling $20). Cost control and complete cleanup come first. Profile `ensah` (`aws login` + `credential_process`), never root, no access keys. *(Before: a friend's account; the findings below were written for it.)* |

## 1. Status

| Item | State |
|---|---|
| Original guide ↔ repository consistency (40 code blocks) | ✅ identical at audit time. The French guide is now replaced by the English docs in `docs/`, which reference the files instead of copying code. |
| Local static checks (`make check`) | ✅ shell syntax, Python syntax, 19 unit tests, YAML, terraform fmt, secret scan |
| CI checks (shellcheck, kubeconform, gitleaks, terraform validate, Docker build) | ⏳ run on the pull request |
| Audit findings | ✅ 3 BLOCKER and 5 MAJOR resolved in code; B1 (workstation) needs the installs in [setup.md](setup.md) |
| AWS read-only checks (identity, quotas, Spot dry run, collisions) | ✅ 2026-12-04: 71 PASS, 1 FAIL (budget credits), 0 BLOCKED — see §9 |
| Measurements | ⏳ none yet: every value in [RESULTS.md](RESULTS.md) stays empty until measured |

## 2. Method

- **Consistency:** every `**path**` + code block in the original guide was compared byte for byte with its file.
- **Static checks:** run with installed tools only.
- **App test:** `app/app.py` was run and its endpoints were called, including SIGTERM handling.
- **Fact checks:** time-sensitive facts were checked against GitHub releases, the pinned sources (Karpenter
  v1.15.3, eksctl v0.232.0) and the official AWS and GitHub docs.
- **No AWS command was run.**

### Time-sensitive facts (checked 2026-11-30)

| Claim | Status | Confidence |
|---|---|---|
| Karpenter 1.15.3 is the latest release | ✅ 2026-11-20 | High |
| K8s 1.36 needs Karpenter ≥ 1.13; 1.37 is not in Karpenter 1.15's matrix | ✅ keep EKS 1.36 | High |
| EKS 1.36 in standard support | ✅ GA on EKS 2026-06-02 | Med-high |
| eksctl 0.232.0, with `kubeSchedulerConfig` and `zonalShiftConfig` | ✅ (EKS scheduler config needs ≥ 1.31, no extra charge) | High / Med |
| Karpenter CloudFormation @v1.15.3: 6 policies incl. ZonalShift, SQS `${ClusterName}`, 5 EventBridge rules | ✅ | High |
| Helm `settings.enableZonalShift`; our eksctl config and Helm flags match the official guide | ✅ (controller resources reduced to fit the t3.large) | High |
| Dashboard metric names exist in Karpenter 1.15.3 | ✅ | High |
| SQS message of `simulate-spot-interruption.sh` matches Karpenter's parser | ✅ | High |
| kube-prometheus-stack values keys (chart 94.3.0) | ✅, and the chart is now pinned | High |
| `actions/checkout@v6`, `hashicorp/setup-terraform@v4`, AWS provider `~> 6.0` (6.74.0) | ✅ | High |
| FIS $0.10 per action-minute; reports $5 each (not enabled) | ✅ | Med-high |
| GitHub Free cannot protect private branches | ✅ | High |
| Spot ≈ $0.035/h per `.large`; default quotas of 5 vCPU | estimates: measure with `make costs` and `make account-check` | — |

## 3. Findings and status

**Severity scale:**

- **BLOCKER:** prevents safe execution, or risks cost on the wrong or unbounded scale.
- **MAJOR:** a requirement is unmet, or there is a real security or cost exposure.
- **MINOR:** a defect with a workaround.
- **NICE:** an improvement.

| ID | Severity | Problem (at the audited baseline) | Status |
|---|---|---|---|
| B1 | BLOCKER | Workstation lacked AWS CLI, eksctl, helm, jq (and kubectl/terraform in WSL); Docker not integrated; no `ensah` profile | ⏳ follow [setup.md](setup.md) |
| B2 | BLOCKER | No `AWS_PROFILE`, no account check, no root check; `export X="$(…)"` hid failures | ✅ `env.sh` exports `AWS_PROFILE=ensah` and checks identity, account and AMI alias; `scripts/lib/common.sh` adds `require_aws` + `require_kube`; `env.local.sh` (gitignored) holds `EXPECTED_ACCOUNT_ID`; `cost_analysis.py` checks identity |
| B3 | BLOCKER | Cleanup could uninstall Karpenter with nodes still running, could hang, deleted the Karpenter stack before the cluster, and its final check always passed and listed the owner's resources | ✅ new `99-cleanup.sh` (timeouts, EC2/IAM fallbacks, eksctl before CloudFormation, retry, CLI fallback without tfstate) + read-only `check-leftovers.sh` (project-scoped, exit 1 if anything remains) |
| M1 | MAJOR | `.gitignore` missed `tfplan`, tfvars, `.env`, keys, kubeconfig, editor files | ✅ |
| M2 | MAJOR | Budget alerts went to one address | ✅ `alert_emails` list (2–10, validated) |
| M3 | MAJOR | Account-wide budget on someone else's account | ✅ kept as the safety net (limit agreed with the owner) + optional tag-filtered project budget |
| M4 | MAJOR | No kubectl context check | ✅ `require_kube` in every kubectl script |
| M5 | MAJOR | Untagged Karpenter stack (SQS, EventBridge, IAM), FIS experiments, optional LB | ✅ `--tags project=…` on the stack and experiments; LB annotation in the runbook |
| m1 | MINOR | CI: duplicate runs, no `permissions`, unpinned kubeconform, no shellcheck/tests/secret scan | ✅ CI runs `scripts/local-checks.sh` (same as local) + terraform validate + Docker build; pinned tools; least privilege |
| m2 | MINOR | kube-prometheus-stack chart not pinned | ✅ `KPS_VERSION=94.3.0` |
| m3 | MINOR | Scripts depended on one person's local Terraform state | ✅ ECR and FIS template looked up with the AWS CLI |
| m4 | MINOR | Account ID and Grafana password printed (visible in the video) | ✅ ID masked; password command shown instead of the password |
| m5 | MINOR | Install commands failed on Ubuntu 24.04 (unzip order, PEP 668) | ✅ [setup.md](setup.md) |
| m6 | MINOR | Availability window not anchored at the test start | ✅ test scripts print t0; the report accepts an RFC 3339 start |
| m7 | MINOR | Node selection error handling; terminate without ownership check | ✅ friendly errors, cluster-tag check, confirmation prompt |
| m8 | MINOR | Guide advised bigger nodes with higher quotas; no topology spread | ✅ `instance-cpu: ["2"]` kept and explained; zone spread (`ScheduleAnyway`) |
| m9 | MINOR | Untainted NodePools: a stray Pending pod could trigger a Spot node | ✅ `30-install-karpenter.sh` warns about Pending pods before installing |
| m10 | MINOR | Day-1 check incomplete | ✅ guard, collisions, VPC capacity, Spot service-linked role, billing access, default-VPC case |
| m11 | MINOR | Cost table cited "t3" Spot app nodes | ✅ [cost-analysis.md](cost-analysis.md) |
| n1 | NICE | Broad AWS-managed FIS policy | ✅ inline policy: `SendSpotInstanceInterruptions` only on this cluster's Spot nodes |
| n2 | NICE | Readiness `failureThreshold: 1`, 1 s timeout | ✅ 2 / 2 s |
| n3 | NICE | Base image pinned by tag only | open (pin the digest before the final recording) |
| n4 | NICE | No Terraform lock file | open (after the first `terraform init`, commit `.terraform.lock.hcl` with `linux_amd64` + `windows_amd64` hashes) |
| n5 | NICE | Inaccurate `kubeProxy` comment | ✅ |
| n6 | NICE | Public EKS endpoint (IAM-authenticated) | documented in [architecture.md](architecture.md) (optional `publicAccessCIDRs`) |
| n7 | NICE | No session journal | ✅ [JOURNAL.md](JOURNAL.md) |
| n8 | NICE | Karpenter at 500m/768Mi | kept; watch for OOMKilled |

**Verified correct, unchanged:**

- eksctl config: no NAT; the MNG defaults to public subnets; Pod Identity; add-ons; zonal shift; scheduler config.
- EC2NodeClass and NodePools: public-subnet AND selector, weights, consolidation, AMI pinning.
- vCPU math at default quotas.
- Install order: monitoring before Karpenter.
- PDB, `preStop` and probes: 5 s + 3 s ≪ 30 s grace ≪ 120 s notice.
- FIS template, cost-script logic, Grafana PromQL joins.

**Added beyond the audit:**

- Unit tests (`tests/`).
- `Makefile`, `scripts/local-checks.sh`.
- `.editorconfig`, `.pre-commit-config.yaml`.
- Graceful-drain function made testable; HTML escaping in the app.
- English everywhere.
- `CLAUDE.md` and `.claude/` (AI-agent settings with "ask" rules for every billable command).

## 4. Readiness gates

| Gate | Where | State |
|---|---|---|
| Workstation tools in WSL (AWS CLI ≥ 2.32, eksctl, kubectl, Helm, Terraform, jq) + Docker WSL integration | [setup.md §1](setup.md) | ✅ 2026-12-04 |
| Standalone account on the Paid plan | [setup.md §2.1](setup.md) | ✅ PAID, no AWS Organizations |
| IAM user `spotguard-operators` group (scoped policies + guardrails), MFA, no access keys | [setup.md §2.2](setup.md) | ✅ policies match the repo (19/19 simulated behaviours); no static keys; MFA to confirm by the owner |
| Profiles `ensah-login` (`aws login`) + `ensah` (`credential_process`) | [setup.md §2.3](setup.md) | ✅ AWS CLI, Terraform, eksctl and boto3 authenticate |
| `make env-local` + `terraform.tfvars` (`enable_account_budget = false`) | [setup.md §2.4](setup.md) | ✅ |
| Read-only account check (`make account-check`): plan, SCPs, quotas, Spot/On-Demand/CreateFleet dry runs, IAM simulation, EKS, FIS, budgets | [setup.md §2.5](setup.md) | ⚠️ all PASS except budgets (no budget excludes credits) |
| NodePool limits adapted to the real quotas | [setup.md, table](setup.md) | ✅ quotas 5/5 vCPU: defaults kept (Spot 4, On-Demand 2) |
| Billing settings: credits' applicable products, budgets excluding credits, Cost Explorer opened | [setup.md §2.6](setup.md) | ⚠️ products OK; `SpotGuard-Budget` must exclude credits |
| `project` cost allocation tag activated (after the first `make tf-apply`) | [setup.md §2.6](setup.md) | ⏳ |
| Account-readiness PR merged, CI green | GitHub | ✅ PR #2 merged (`84c5851`), CI green; partner review pending |

## 5. Execution plan

Sessions S1–S6 and the start/end checklists: [runbook.md](runbook.md) and [deliverables.md §5](deliverables.md).

- Every billable command needs an explicit "go".
- Every session ends with `make cleanup` printing **"nothing left ✅"**.
- Estimated AWS cost: **≈ $1 per session, ≈ $4–6 in total**. Cost Explorer gives the real figure.

## 6. Test campaign

Protocols: [testing.md](testing.md). Results: [RESULTS.md](RESULTS.md). Tag `v0.1.0` after T1.

## 7. Task split

| Area | Owner | Reviewer |
|---|---|---|
| AWS account, guards, cleanup, budgets, Terraform, eksctl, Karpenter, NodePool limits | Rida | Amine |
| App, unit tests, manifests, monitoring, CI, cost analysis | Amine | Rida |
| Tests T2, T3, T4 | Rida | — |
| Tests T1, T5, T6 + `make costs` | Amine | — |
| Report, slides, video | both (see [deliverables.md](deliverables.md)) | cross-review |

## 8. Deliverables gap

- **Report, slides, video:** nothing produced yet; outline, slide plan and video script are in [deliverables.md](deliverables.md).
- **Measurements:** all pending, following [RESULTS.md](RESULTS.md).
- **Figures:** export the Mermaid diagrams from [architecture.md](architecture.md); capture Grafana before,
  during and after an interruption; Cost Explorer ≥ 24 h after the last session.
- **Professor access:** the repository is private. Add the supervisor as a read-only collaborator, or make
  the repository public after a final secret scan.

## 9. Account readiness review (2026-12-03, personal account)

Second audit, after the switch to a personal AWS account. Read-only: no AWS call was made. The results of
`make account-check` are recorded here once the operator profile works (no account ID, no e-mail).

| ID | Severity | Problem | Status |
|---|---|---|---|
| R1 | MAJOR | Rules and docs described a friend's account (owner, two alert addresses) | ✅ personal account with credits; same explicit-"go" rules |
| R2 | MAJOR | "SCP error → switch to the Paid plan" was wrong: the managed SCPs of the "new AWS experience" sign-up deny `CreateFleet` and Spot on the Free **and** the Paid plan | ✅ [setup.md §2.1](setup.md), [troubleshooting.md](troubleshooting.md) |
| R3 | MAJOR | `00-check-account.sh` missed the plan, Organizations/SCPs, `CreateFleet`, IAM, instance types per AZ, EKS/FIS availability and budget credits; its Spot dry run used only `t3.micro` | ✅ rewritten: PASS/FAIL/BLOCKED/INFO lines and exit code |
| R4 | MAJOR | Long-term access keys assumed (`aws configure`) | ✅ `aws login` + `credential_process` (Go SDK v2 tools, Terraform and eksctl, do not support `aws login` directly) |
| R5 | MAJOR | Terraform always created `spotguard-budget`, a duplicate of the console budget; `alert_emails` required 2 addresses | ✅ `enable_account_budget`; 0–10 addresses with preconditions |
| R6 | MINOR | The account check and the guards printed the full account ID | ✅ masked; `make env-local` writes `env.local.sh` from STS |
| R7 | MINOR | The budget check reported "DENIED" when an account had no budget | ✅ fixed in the rewrite |
| R8 | MAJOR | No documented IAM permission set | ✅ [`iam/`](../iam/) policies + `tests/test_iam_policies.py` + [setup.md §2.2](setup.md) |
| R9 | NICE | FIS role trust policy without confused-deputy guard | ✅ `aws:SourceAccount` + `aws:SourceArn` |
| R10 | NICE | No Terraform lock file (n4) | ✅ `terraform/.terraform.lock.hcl` (`linux_amd64` + `windows_amd64`) |
| R11 | NICE | Claude settings did not deny the login cache, credential export or access-key creation | ✅ `.claude/settings.json` |
| R12 | MINOR | `99-cleanup.sh`: `kubectl … \| grep -q` under `pipefail` could fail by race (shellcheck SC2337) and skip the Kubernetes-side cleanup | ✅ plain string match |
| R13 | BLOCKER | Infra review: the operator policy lacked `iam:ListEntitiesForPolicy`, which CloudFormation needs to **delete** the Karpenter stack's managed policies: every teardown would have failed | ✅ added; teardown actions are now simulated too |
| R14 | MAJOR | Karpenter 1.15 creates its instance profiles under `/karpenter/<region>/<cluster>/…`, outside the policy's `spotguard_*` scope: cleanup would be denied | ✅ path added |
| R15 | MAJOR | The IAM user cannot assign its own MFA device; `init-env-local.sh` was not executable; old static keys could silently override `credential_process` | ✅ root assigns MFA ([setup.md §2.2](setup.md)); mode 100755 + test; static-key check in the scripts |
| R16 | MINOR | Terraform budget default/name close to the console budget, no Terraform account guard, account IDs printed by `check-leftovers.sh` and Terraform, `events:*` on every rule, role assumption possible | ✅ `enable_account_budget = false`, `spotguard-tf-*` names, `allowed_account_ids`, masked output, `rule/Karpenter-spotguard*`, `sts:AssumeRole` denied |

Cleanup coverage re-verified, unchanged:

- Karpenter instances (cluster tag), launch templates (`karpenter.k8s.aws/cluster`), instance profiles of
  `KarpenterNodeRole-spotguard`, EBS volumes (`deleteOnTermination`);
- the eksctl VPC, NAT, EIP and stacks, the SQS queue, load balancers (cluster tag), running FIS experiments.

No NAT gateway, load balancer, persistent volume or CloudWatch Logs group is created.

### Readiness results (2026-12-04, read-only, $0)

| Check | Result |
|---|---|
| Workstation (WSL) | ✅ AWS CLI 2.43.2, eksctl 0.232.0, kubectl 1.36.7, Helm 3.22.1, Terraform 1.17.3, Docker 29.8.2 without sudo (BuildKit 0.33.1), venv boto3 1.44.18 |
| Identity | ✅ IAM user via `aws login` + `credential_process`, never root, no static keys; Terraform, eksctl and boto3 authenticate |
| Plan, Organizations | ✅ Paid plan (ACTIVE), standalone account (no SCP); remaining credits 120 USD |
| vCPU quotas | ✅ On-Demand standard 5, Spot standard 5 (applied): NodePool defaults kept |
| Dry runs | ✅ Spot `RunInstances` (c6i.large), On-Demand `RunInstances` (t3.large), **`CreateFleet` Spot: `DryRunOperation`** |
| IAM simulation | ✅ 50/50 creation and teardown actions allowed; deployed policies match the repository (19/19 behaviours) |
| Capacity indicators (INFO) | 6 AZs; t3.large in 5 AZs; 10/10 Spot candidates in ≥ 2 AZs; placement score 9/10 in 5 zones |
| EKS, FIS | ✅ 1.36 standard support until 2027-08-02; `eks-pod-identity-agent` and `metrics-server` available; FIS Spot interruption action available |
| Collisions, VPCs | ✅ none; 1 VPC of 5 |
| Budgets | ❌ `SpotGuard-Budget` ($20, newer budget format) and `SpotGuard-Zero-Spend` ($1) both measure cost **after** credits: no usage alert while credits pay |
| `make leftovers` | ✅ nothing left |
| `make check` (WSL, all linters) | ✅ all PASS (shellcheck, kubeconform, gitleaks included) |
| `make tf-plan` | ✅ 5 to add (ECR repo + lifecycle, FIS role + policy + template), 0 to change, 0 to destroy, no budget |
| Live prices (`make costs`) | Spot `.large` $0.024–0.047/h, 57–69 % below On-Demand; running cluster ≈ $0.26/h |

**Decision: NO-GO until `SpotGuard-Budget` excludes credits** (Budgets → Edit → Filters → Charge type →
exclude *Credit*); then rerun `make account-check`. Everything else is ready.
