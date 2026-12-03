# References

Versions, commands and prices were checked on 2026-11-30. Check the versions again before each session, and
cite the date of every measurement in the report.

## Karpenter

- Getting Started with Karpenter (v1.15) — <https://karpenter.sh/docs/getting-started/getting-started-with-karpenter/>
- Disruption (interruption, consolidation) — <https://karpenter.sh/docs/concepts/disruption/>
- Scheduling — <https://karpenter.sh/docs/concepts/scheduling/>
- Compatibility matrix — <https://karpenter.sh/docs/upgrading/compatibility/>
- Metrics reference — <https://karpenter.sh/docs/reference/metrics/>
- Releases — <https://github.com/aws/karpenter-provider-aws/releases>
- ARC zonal shift support for Karpenter — <https://aws.amazon.com/about-aws/whats-new/2026/05/karpenter-arc-zonal-shift/>

## Amazon EKS and eksctl

- Kubernetes versions on EKS — <https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html>
- EKS pricing — <https://aws.amazon.com/eks/pricing/>
- Control plane configuration (scheduler scoring strategy) — <https://docs.aws.amazon.com/eks/latest/userguide/control-plane-configuration.html>
- Community add-ons (metrics-server) — <https://docs.aws.amazon.com/eks/latest/userguide/community-addons.html>
- eksctl and Spot Instances — <https://docs.aws.amazon.com/eks/latest/eksctl/spot-instances.html>
- eksctl releases — <https://github.com/eksctl-io/eksctl/releases>

## Amazon EC2 Spot

- Spot quotas — <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/using-spot-limits.html>
- Rebalance recommendations — <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/rebalance-recommendations.html>
- Initiate a Spot interruption — <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/initiate-a-spot-instance-interruption.html>
- Price-capacity-optimized allocation strategy — <https://aws.amazon.com/blogs/compute/introducing-price-capacity-optimized-allocation-strategy-for-ec2-spot-instances/>
- Spot Instance Advisor — <https://aws.amazon.com/ec2/spot/instance-advisor/>
- Run Kubernetes clusters for less (EKS + Spot) — <https://aws.amazon.com/getting-started/hands-on/amazon-eks-with-spot-instances>

## AWS FIS, billing and accounts

- AWS FIS Spot interruption tutorial — <https://docs.aws.amazon.com/fis/latest/userguide/fis-tutorial-spot-interruptions.html>
- AWS FIS pricing — <https://aws.amazon.com/fis/pricing/>
- Free and Paid plans — <https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html>
- `freetier get-account-plan-state` (plan type, remaining credits) — <https://docs.aws.amazon.com/cli/latest/reference/freetier/get-account-plan-state.html>
- Sign up for AWS: new experience vs advanced — <https://docs.aws.amazon.com/accounts/latest/reference/sign-up-for-aws.html>
- SCPs of the new account experience — <https://docs.aws.amazon.com/accounts/latest/reference/scps-and-rcps-for-projects.html>
- AWS Budgets pricing (budgets without actions are free) — <https://aws.amazon.com/aws-cost-management/aws-budgets/pricing/>
- Public IPv4 address pricing — <https://aws.amazon.com/blogs/aws/new-aws-public-ipv4-address-charge-public-ip-insights/>

## Authentication and IAM (checked 2026-12-03)

- `aws login` (console credentials for the CLI, AWS CLI ≥ 2.32, `--remote`, `credential_process` workaround) — <https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html>
- Login credentials provider: SDK support table (Go SDK v2 not supported; boto3 needs CRT) — <https://docs.aws.amazon.com/sdkref/latest/guide/feature-login-credentials.html>
- `SignInLocalDevelopmentAccess` managed policy — <https://docs.aws.amazon.com/signin/latest/userguide/security-iam-awsmanpol.html>
- eksctl minimum IAM policies — <https://docs.aws.amazon.com/eks/latest/eksctl/minimum-iam-policies.html>
- IAM policy simulation (`SimulatePrincipalPolicy`, `OrganizationsDecisionDetail`) — <https://docs.aws.amazon.com/IAM/latest/APIReference/API_OrganizationsDecisionDetail.html>
- EKS cluster versions API (standard vs extended support) — <https://docs.aws.amazon.com/cli/latest/reference/eks/describe-cluster-versions.html>
- AWS FIS actions reference — <https://docs.aws.amazon.com/fis/latest/userguide/fis-actions-reference.html>

## Observability and tooling

- kube-prometheus-stack — <https://github.com/prometheus-community/helm-charts>
- eks-node-viewer — <https://github.com/awslabs/eks-node-viewer>
- kubeconform — <https://github.com/yannh/kubeconform>
- GitHub protected branches (plan availability) — <https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches>
