# Setup: workstation and AWS account

## 1. Workstation (Windows 11 + WSL2 Ubuntu 24.04)

Run **everything in WSL Ubuntu**:

- Clone the repository inside the Linux file system (`~/code/spot-k8s-ensah`), not under `/mnt/c`.
  It is faster and keeps the scripts' executable bits.
- Edit with VS Code "Remote - WSL".
- On macOS or Linux, the same commands apply (Homebrew equivalents on macOS).

### Required tools

| Tool | Version | Check |
|---|---|---|
| AWS CLI v2 | ≥ 2.36 | `aws --version` |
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

# AWS CLI v2
curl -sSLo /tmp/awscliv2.zip https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip \
  && unzip -qo /tmp/awscliv2.zip -d /tmp && sudo /tmp/aws/install --update && aws --version

# eksctl 0.232.0 (checksum verified)
cd /tmp && curl -sSLO https://github.com/eksctl-io/eksctl/releases/download/v0.232.0/eksctl_Linux_amd64.tar.gz \
  && curl -sSL https://github.com/eksctl-io/eksctl/releases/download/v0.232.0/eksctl_checksums.txt | grep Linux_amd64 | sha256sum -c - \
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

# Python dependencies of scripts/cost_analysis.py (Ubuntu 24.04 blocks system-wide pip: PEP 668)
python3 -m venv ~/.venvs/spot && ~/.venvs/spot/bin/pip install boto3 matplotlib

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

### Git in WSL

```bash
git config --global user.name  "Your Name"
git config --global user.email "your-verified-github-email@example.com"
git config --global credential.helper "/mnt/c/Program\ Files/Git/mingw64/bin/git-credential-manager.exe"
mkdir -p ~/code && cd ~/code && git clone https://github.com/Ridadata/spot-k8s-ensah.git && cd spot-k8s-ensah
cp .githooks/pre-push .git/hooks/pre-push && chmod +x .git/hooks/pre-push   # blocks direct pushes to main
make check
```

> Do **not** set `core.hooksPath` for this repository: it would bypass a global hooks setup. Copying the
> hook into `.git/hooks` works in every case.

## 2. AWS account readiness

The account belongs to a **friend who pays the bill**. Rules:

- Use your **own IAM user** (never root).
- Every resource-changing command is approved before it runs.
- Every session ends with a verified cleanup.

### Checklist

- [ ] **Profile:** `aws configure --profile ensah` (region `us-east-1`, output `json`) with **your IAM user's**
      access keys. `AWS_PROFILE=ensah aws sts get-caller-identity` must show `arn:aws:iam::<owner-account>:user/<you>`.
- [ ] **MFA:** if a policy enforces MFA on API calls, get session credentials first
      (`aws sts get-session-token --serial-number <mfa-arn> --token-code <code>`), or use a profile with `mfa_serial`.
      Terraform cannot prompt for MFA: run `eval "$(aws configure export-credentials --profile ensah --format env)"` before it.
- [ ] **Day-1 check (read-only):** `export AWS_PROFILE=ensah && ./scripts/00-check-account.sh`.
      It prints the identity, the vCPU quotas, a Spot dry run, name collisions, VPC capacity, the Spot
      service-linked role and billing access.
- [ ] **Account guard:** `cp env.local.sh.example env.local.sh`, then set `EXPECTED_ACCOUNT_ID`, after
      confirming with the owner that the ID is theirs. From then on, `source ./env.sh` refuses any other account.
- [ ] **Quotas:** On-Demand standard (`L-1216C47A`) ≥ 4 and Spot standard (`L-34B43A08`) ≥ 4 for the default
      design. Request an increase only if needed: it is a write action, so get the owner's OK first.
      Keep it modest (8–16): the quota is the only hard spending cap.
- [ ] **Spot allowed:** the dry run prints `OK`. A *service control policy* error means a Free-plan account:
      the owner must switch to the Paid plan.
- [ ] **Billing access:** the owner (root) enables *IAM user and role access to Billing information*. This is
      needed for the Terraform budgets and the Cost Explorer captures.
- [ ] **Cost Explorer** enabled by the owner. After the first `terraform apply`, the owner also activates the
      **`project` cost allocation tag**; data appears about 24 h later.
- [ ] **Budget e-mails:** in `terraform/terraform.tfvars`, `alert_emails` lists **you and the owner**, and the
      account-wide `monthly_budget_usd` is agreed with the owner.
- [ ] *(Optional, owner)* Cost Anomaly Detection (free). Plan to deactivate your access keys at the end of the project.

### NodePool limits vs the real quotas

| Quotas found (vCPU) | `spot` limit | `on-demand` limit | Effect on tests |
|---|---|---|---|
| Spot ≥ 5, On-Demand ≥ 5 | 4 (default) | 2 (default) | T2 replacement goes through the On-Demand fallback, then back to Spot; T5 with `inflate=1` |
| Spot ≥ 8 | 4 (to demo the fallback) or 6 | 2 | With 6, the T2 replacement is directly Spot and T5 needs `inflate=2` |
| On-Demand = 4 | — | 2 | OK (system 2 + fallback 2) |
| On-Demand < 4 or Spot < 4 | — | — | **NO-GO**: ask the owner to request an increase to 8 |

## 3. Team access to the cluster

eksctl makes the cluster creator a cluster admin. To give the other member access (with their own IAM user
in the same account), run once per cluster, after approval:

```bash
aws eks create-access-entry --cluster-name "$CLUSTER_NAME" --principal-arn arn:aws:iam::<ACCOUNT>:user/<partner>
aws eks associate-access-policy --cluster-name "$CLUSTER_NAME" --principal-arn arn:aws:iam::<ACCOUNT>:user/<partner> \
  --policy-arn arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy --access-scope type=cluster
```

Only one person creates the cluster per session. The Terraform state is local: one person runs Terraform
and backs up `terraform/terraform.tfstate` privately (never in Git). The scripts look up ECR and the FIS
template by name, so either member can run them.
