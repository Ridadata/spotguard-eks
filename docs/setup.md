# Setup: workstation and AWS account

## 1. Workstation (Windows 11 + WSL2 Ubuntu 24.04)

Run the **AWS tooling in WSL Ubuntu**:

- Either clone the repository inside the Linux file system (`~/code/spotguard-eks`): faster, and the
  scripts keep their executable bits.
- Or keep a single working copy on Windows and use it from WSL (`cd /mnt/c/Users/<you>/…/spot-k8s-ensah`).
  The repository enforces LF line endings, so the scripts run unchanged. Then run **git from Windows only**
  (Git Bash, VS Code), so the two git installations never share one index.
- Edit with VS Code ("Remote - WSL" for the first option).
- On macOS or Linux, the same commands apply (Homebrew equivalents on macOS).

### Required tools

| Tool | Version | Check |
|---|---|---|
| AWS CLI v2 | ≥ 2.32 (needed by `aws login`) | `aws --version` |
| eksctl | ≥ 0.230 (tested 0.232.0) | `eksctl version` |
| kubectl | 1.35–1.37 (cluster ± 1 minor) | `kubectl version --client` |
| Helm | ≥ 3.8 (OCI support) or 4.x | `helm version` |
| Terraform | ≥ 1.6 | `terraform version` |
| Docker Desktop with WSL integration | recent, BuildKit | `docker version` (must show a *Server* section) |
| jq, gettext (`envsubst`), git, curl, unzip, make, tmux | — | `envsubst --version` |
| Python 3.10+ (venv with `boto3`, `matplotlib`) | — | `~/.venvs/spot/bin/python -c "import boto3"` |
| shellcheck, yamllint, kubeconform, gitleaks | for `make check` | `shellcheck --version` |
| eks-node-viewer *(optional, very visual)* | 0.7.x | `eks-node-viewer --help` |

### Install commands (WSL Ubuntu 24.04)

```bash
# Base packages (unzip BEFORE the AWS CLI)
sudo apt-get update && sudo apt-get install -y unzip jq gettext-base git curl ca-certificates gnupg \
  lsb-release tmux make python3-venv shellcheck yamllint

# AWS CLI v2 (latest; aws login needs >= 2.32)
curl -sSLo /tmp/awscliv2.zip https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip \
  && unzip -qo /tmp/awscliv2.zip -d /tmp && sudo /tmp/aws/install --update && aws --version

# eksctl 0.232.0 (checksum verified)
cd /tmp && curl -sSLO https://github.com/eksctl-io/eksctl/releases/download/v0.232.0/eksctl_Linux_amd64.tar.gz \
  && curl -sSL https://github.com/eksctl-io/eksctl/releases/download/v0.232.0/eksctl_checksums.txt | grep 'eksctl_Linux_amd64.tar.gz$' | sha256sum -c - \
  && tar -xzf eksctl_Linux_amd64.tar.gz && sudo install -m 0755 eksctl /usr/local/bin/ && eksctl version

# kubectl 1.36.x (checksum verified)
KV="$(curl -sSL https://dl.k8s.io/release/stable-1.36.txt)" \
  && curl -sSLO "https://dl.k8s.io/release/${KV}/bin/linux/amd64/kubectl" \
  && curl -sSLO "https://dl.k8s.io/release/${KV}/bin/linux/amd64/kubectl.sha256" \
  && echo "$(cat kubectl.sha256)  kubectl" | sha256sum -c - \
  && sudo install -m 0755 kubectl /usr/local/bin/ && kubectl version --client

# Helm
curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash && helm version

# Terraform (HashiCorp apt repository)
wget -qO- https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" \
  | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt-get update && sudo apt-get install -y terraform && terraform version

# Python dependencies of scripts/cost_analysis.py and scripts/analyze_session.py (Ubuntu 24.04 blocks
# system-wide pip: PEP 668). Versions pinned to the environment in which `make analyze` was verified to
# regenerate every committed figure byte-identically: Python 3.12.3, Ubuntu 24.04.5 (WSL2).
python3 -m venv ~/.venvs/spot && ~/.venvs/spot/bin/pip install \
  boto3==1.44.18 botocore==1.44.18 matplotlib==3.11.2 numpy==2.5.5 pillow==13.0.0 \
  contourpy==1.4.0 fonttools==4.69.1 kiwisolver==1.5.1

# Pinned linters + optional node viewer
curl -sSL https://github.com/yannh/kubeconform/releases/download/v0.8.0/kubeconform-linux-amd64.tar.gz \
  | tar xz -C /tmp kubeconform && sudo install -m 0755 /tmp/kubeconform /usr/local/bin/
curl -sSL https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz \
  | tar xz -C /tmp gitleaks && sudo install -m 0755 /tmp/gitleaks /usr/local/bin/
curl -sSLo /tmp/eks-node-viewer https://github.com/awslabs/eks-node-viewer/releases/download/v0.7.4/eks-node-viewer_Linux_x86_64 \
  && sudo install -m 0755 /tmp/eks-node-viewer /usr/local/bin/
```

### Docker

Docker Desktop → *Settings → Resources → WSL integration* → enable **Ubuntu**, then start Docker Desktop.
`docker version` in WSL must show a *Server* section.

### Git in WSL (only if you cloned inside WSL)

```bash
git config --global user.name  "Your Name"
git config --global user.email "your-verified-github-email@example.com"
git config --global credential.helper "/mnt/c/Program\ Files/Git/mingw64/bin/git-credential-manager.exe"
mkdir -p ~/code && cd ~/code && git clone https://github.com/Ridadata/spotguard-eks.git && cd spotguard-eks
cp .githooks/pre-push .git/hooks/pre-push && chmod +x .git/hooks/pre-push   # blocks direct pushes to main
make check
```

> Do **not** set `core.hooksPath` for this repository: it would bypass a global hooks setup. Copying the
> hook into `.git/hooks` works in every case.

## 2. AWS account readiness

The project runs on **Rida's personal AWS account**: Free Tier credits pay first, then his own card. The
rules do not change: every billable or destructive command is approved before it runs, and every session
ends with a verified cleanup.

### 2.1 Account type: standalone account on the Paid plan

AWS has two sign-up paths, and only one works for this project:

| Sign-up path | Spot and `CreateFleet` (Karpenter) | AWS FIS | Verdict |
|---|---|---|---|
| **Sign up for AWS (advanced)**: standalone account | ✅ on the Paid plan | ✅ on the Paid plan | **Use it** |
| "New AWS experience" (Builder ID, projects) | ❌ its managed SCPs deny `ec2:CreateFleet`, `ec2:RequestSpotInstances` and Spot `RunInstances` on **both** the Free and the Paid plan | — | Blocked |

- **Free plan:** no AWS FIS; some services and instance types are restricted; the account closes after
  6 months or when the credits run out. Upgrade to the **Paid plan** before the first session. The upgrade
  is irreversible, and the remaining credits keep applying to the bills.
- A new-experience account can only be fixed by *activating advanced features* (irreversible, it removes the
  spend limit) and then editing its SCPs, or by creating a standalone account.
- `make account-check` verifies both points: plan `PAID`, and "standalone account: no AWS Organizations".

### 2.2 Operator identity: an IAM user, `aws login`, no access keys

Done once, in the console, **by the account owner** (root, with MFA). An AI agent never handles root
credentials.

1. *Account* → **IAM user and role access to Billing information** → *Activate IAM access*.
2. **IAM → Policies → Create policy → JSON**:
   - paste [`iam/spotguard-operator-policy.json`](../iam/spotguard-operator-policy.json), name it `SpotGuardOperator`;
   - paste [`iam/spotguard-guardrails-policy.json`](../iam/spotguard-guardrails-policy.json), name it `SpotGuardGuardrails`.
3. **IAM → User groups → Create group** `spotguard-operators` with these six policies:

   | Policy | Why |
   |---|---|
   | `AmazonEC2FullAccess` (AWS managed) | eksctl's documented minimum: VPC, launch templates, Auto Scaling, Spot service-linked role |
   | `AWSCloudFormationFullAccess` (AWS managed) | eksctl stacks and the Karpenter stack |
   | `SignInLocalDevelopmentAccess` (AWS managed) | `aws login` |
   | `AWSBillingReadOnlyAccess` (AWS managed) | Read budgets, credits and the plan; Cost Explorer in the console |
   | `SpotGuardOperator` | EKS. IAM writes **only** on `eksctl-spotguard-*`, `spotguard-*`, `KarpenterNodeRole-spotguard`, `KarpenterController*-spotguard`, the Karpenter instance profiles (path `/karpenter/us-east-1/spotguard/`) and the EKS OIDC provider. The `spotguard` SQS queue, the `Karpenter-spotguard*` EventBridge rules, ECR `spotguard/*`, FIS, the Terraform budgets `spotguard-tf-*`. Read-only checks |
   | `SpotGuardGuardrails` | **Deny**: purchases (Reserved Instances, Savings Plans, Dedicated Hosts, Capacity Blocks and Reservations), Marketplace subscriptions, plan upgrade, quota-increase requests, access keys, assuming roles, and every region other than `us-east-1` |

4. **IAM → Users → Create user** (e.g. `rida-spotguard`): console access, custom password, group
   `spotguard-operators`. **Create no access keys.**
5. Still as root: **IAM → Users → the user → Security credentials → Assign MFA device** (authenticator app).
   The operator policies do not let the user manage MFA devices, on purpose.
6. *(Optional)* IAM dashboard → **account alias**, for a simpler sign-in URL.

> **No AdministratorAccess.** If a command fails with `AccessDenied`, the IAM simulation in
> `make account-check` shows which permission is missing: extend `SpotGuardOperator`, do not grant more.
> The operator can only modify budgets named `spotguard-tf-*`; the console budgets (`SpotGuard-*`) are
> never touched by the scripts or Terraform.
>
> **What the scoping protects against:** mistakes and runaway tools (another region, a purchase, someone
> else's resources). It is not a hard boundary against a stolen session: the operator may write inline
> policies on the project's roles. The real protections are MFA, 12-hour sessions and no access keys.

### 2.3 CLI authentication (WSL)

`aws login` turns a console sign-in into temporary credentials: refreshed every 15 minutes, for a session of
up to 12 hours (AWS CLI ≥ 2.32). The **Go SDK v2 does not support it**, and Terraform's AWS provider and
eksctl are built on that SDK. So every tool uses a second profile that reads the login session through
`credential_process`:

```bash
aws login --profile ensah-login --remote    # region us-east-1; open the URL in the Windows browser, sign in (MFA), paste the code
aws configure set credential_process "aws configure export-credentials --profile ensah-login --format process" --profile ensah
aws configure set region us-east-1 --profile ensah
AWS_PROFILE=ensah aws sts get-caller-identity --query Arn --output text    # ends with :user/<your IAM user>, never :root
```

Resulting `~/.aws/config`:

```ini
[profile ensah-login]
login_session = arn:aws:iam::<account>:user/<iam-user>
region = us-east-1

[profile ensah]
credential_process = aws configure export-credentials --profile ensah-login --format process
region = us-east-1
```

- `env.sh` exports `AWS_PROFILE=ensah`: the scripts, Terraform, eksctl, kubectl (`aws eks get-token`), Helm
  and boto3 all use it.
- WSL has no browser, hence `--remote`. After 12 hours, run `aws login --profile ensah-login --remote` again.
  End the day with `aws logout --profile ensah-login`.
- The cached tokens live in `~/.aws/login/cache`, outside the repository. Never copy, print or export them.

### 2.4 Local configuration

```bash
make env-local                                                     # env.local.sh from STS; the account ID is never printed
cp terraform/terraform.tfvars.example terraform/terraform.tfvars   # then edit
```

- `enable_account_budget = false` is the default: keep it when budgets already exist in the console (no
  duplicate), with `alert_emails = []`. Set it to `true` only on an account without any budget.
- Both files are ignored by Git, like tfstate, tfplan, kubeconfig and `results/`.
- `source ./env.sh` also exports `TF_VAR_expected_account_id`: Terraform then refuses any other account, and
  `make tf-plan` / `make tf-apply` refuse to run without it.
- **Coming from access keys?** Remove the `[ensah]` section from `~/.aws/credentials` (static keys override
  `credential_process`), deactivate those keys in IAM, then `./scripts/init-env-local.sh --force`.

### 2.5 Readiness check (read-only)

`make account-check` works before `env.local.sh` exists. It creates nothing, prints one line per check
(PASS, FAIL, BLOCKED or INFO), and exits non-zero on FAIL or BLOCKED:

- identity (IAM user, never root, expected account), Region and Availability Zones;
- **plan** (`freetier get-account-plan-state` = `PAID`) and remaining credits;
- **Organizations and SCPs** (a standalone account is expected);
- vCPU quotas: On-Demand standard (`L-1216C47A`) ≥ 4 and Spot standard (`L-34B43A08`) ≥ 4;
- **dry runs**: Spot `RunInstances` (`c6i.large`), On-Demand `RunInstances` (`t3.large`), and **`CreateFleet`**,
  the call Karpenter makes;
- **IAM simulation** of the actions the project needs, on the project resource names;
- instance types per Availability Zone, and the **Spot placement score** (INFO only: no check can guarantee
  Spot capacity);
- EKS 1.36 in standard support (extended support costs $0.60/h) and its add-ons; the FIS Spot interruption action;
- name collisions, free VPC slots, the Spot service-linked role;
- **budgets**: at least one must exclude credits, otherwise it stays at $0 while credits pay and never alerts.

### 2.6 Billing settings

- [ ] **Credits:** *Billing → Credits* → the credit's *Applicable products* cover EKS, EC2 (including Spot),
      VPC (public IPv4), EBS, ECR, FIS and SQS.
- [ ] **At least one budget excludes credits**: *Budgets → Edit → Filters → Charge type → exclude **Credit***
      (older budgets: *Advanced options → untick Credits*). Keep a zero-spend budget that **includes** credits as
      the out-of-pocket alarm: it fires only when something is charged to the card. A budget is an alert,
      never a spending limit: the hard caps are the vCPU quotas and the NodePool `limits.cpu`. Do not tag the
      console budgets `project=spotguard`, or the end-of-project check (`make cleanup-all`) would list them.
- [ ] **Cost Explorer:** open it once. The console is free; the API costs $0.01 per request and is not used.
- [ ] After the first `make tf-apply`: *Billing → Cost allocation tags* → activate **`project`** (data appears
      about 24 h later).
- [ ] *(Optional)* Cost Anomaly Detection (free).

### NodePool limits vs the real quotas

| Quotas found (vCPU) | `spot` limit | `on-demand` limit | Effect on tests |
|---|---|---|---|
| Spot ≥ 5, On-Demand ≥ 5 | 4 (default) | 2 (default) | Observed: the T2/T3 replacement is **Spot** (a node being deleted does not count against the limit); the fallback is shown by T5 with `inflate=1` |
| Spot ≥ 8 | 4 (to demo the fallback) or 6 | 2 | With 6, T5 needs `inflate=2` to reach the fallback; the T2 replacement is Spot either way |
| On-Demand = 4 | — | 2 | OK (system 2 + fallback 2) |
| On-Demand < 4 or Spot < 4 | — | — | **NO-GO**: the account owner requests an increase to 8 in *Service Quotas*, as root (free; the IAM user is denied it on purpose) |

Keep any increase modest (8–16 vCPU): the quota is the only **hard** spending cap.

## 3. Team access to the cluster

eksctl makes the cluster creator a cluster admin. For the other member, the account owner creates a second
IAM user in the `spotguard-operators` group (own `aws login` profile, selected with `AWS_PROFILE` in that
member's `env.local.sh`). Then, once per cluster and after approval:

```bash
aws eks create-access-entry --cluster-name "$CLUSTER_NAME" --principal-arn arn:aws:iam::<ACCOUNT>:user/<partner>
aws eks associate-access-policy --cluster-name "$CLUSTER_NAME" --principal-arn arn:aws:iam::<ACCOUNT>:user/<partner> \
  --policy-arn arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy --access-scope type=cluster
```

Only one person creates the cluster per session. The Terraform state is local: one person runs Terraform
and backs up `terraform/terraform.tfstate` privately (never in Git). The scripts look up ECR and the FIS
template by name, so either member can run them.
