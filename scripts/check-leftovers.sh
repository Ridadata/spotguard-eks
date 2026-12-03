#!/usr/bin/env bash
# READ-ONLY check: is anything from this project still alive (and billing)? Exit code 1 if so.
# Run it at the START and at the END of every session:
#   ./scripts/check-leftovers.sh         start/end of a session (ECR, budget and FIS template are tolerated)
#   ./scripts/check-leftovers.sh --all   end of the project (nothing at all may remain)
# Filters on this project's names and tags only: other resources of the account are never counted.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
require_aws
C="${CLUSTER_NAME}"
LEFT=0
ACTIVE="Name=instance-state-name,Values=pending,running,stopping,stopped"

check() {  # check "label" command... : prints what remains and counts it
  local label="$1" out
  shift
  # 12-digit account IDs (queue URLs, ARNs) are masked: this output ends up in screenshots
  out="$("$@" 2>/dev/null | tr '\t' ' ' | grep -vE '^\s*(None)?\s*$' | sed -E 's/[0-9]{12}/************/g')"
  if [ -n "${out}" ]; then
    echo "!! ${label}"
    while IFS= read -r line; do printf '     %s\n' "${line}"; done <<<"${out}"
    LEFT=$((LEFT + 1))
  else
    echo "OK ${label}"
  fi
}

check "EKS cluster ${C}"                aws eks list-clusters --query "clusters[?@=='${C}']" --output text
check "EC2 instances of the cluster"    aws ec2 describe-instances --filters "Name=tag-key,Values=kubernetes.io/cluster/${C}" "${ACTIVE}" --query 'Reservations[].Instances[].[InstanceId,InstanceType,InstanceLifecycle,State.Name]' --output text
check "EC2 instances tagged project"    aws ec2 describe-instances --filters "Name=tag:project,Values=${PROJECT_TAG:-spotguard}" "${ACTIVE}" --query 'Reservations[].Instances[].[InstanceId,InstanceType,State.Name]' --output text
check "EBS volumes of the cluster"      aws ec2 describe-volumes --filters "Name=tag-key,Values=kubernetes.io/cluster/${C}" --query 'Volumes[].[VolumeId,Size,State]' --output text
check "EBS volumes tagged project"      aws ec2 describe-volumes --filters "Name=tag:project,Values=${PROJECT_TAG:-spotguard}" --query 'Volumes[].[VolumeId,Size,State]' --output text
check "Load balancers of the cluster"   aws resourcegroupstaggingapi get-resources --resource-type-filters elasticloadbalancing:loadbalancer --tag-filters "Key=kubernetes.io/cluster/${C}" --query 'ResourceTagMappingList[].ResourceARN' --output text
check "NAT gateways (eksctl VPC)"       aws ec2 describe-nat-gateways --filter "Name=tag:alpha.eksctl.io/cluster-name,Values=${C}" "Name=state,Values=pending,available" --query 'NatGateways[].NatGatewayId' --output text
check "Elastic IPs (eksctl VPC)"        aws ec2 describe-addresses --filters "Name=tag:alpha.eksctl.io/cluster-name,Values=${C}" --query 'Addresses[].PublicIp' --output text
check "eksctl VPC"                      aws ec2 describe-vpcs --filters "Name=tag:alpha.eksctl.io/cluster-name,Values=${C}" --query 'Vpcs[].VpcId' --output text
check "CloudFormation stacks"           aws cloudformation list-stacks --query "StackSummaries[?StackStatus!='DELETE_COMPLETE' && (starts_with(StackName,'eksctl-${C}-') || StackName=='Karpenter-${C}')].[StackName,StackStatus]" --output text
check "SQS queue ${C}"                  aws sqs list-queues --queue-name-prefix "${C}" --query 'QueueUrls' --output text
check "Karpenter launch templates"      aws ec2 describe-launch-templates --filters "Name=tag:karpenter.k8s.aws/cluster,Values=${C}" --query 'LaunchTemplates[].LaunchTemplateName' --output text
check "Instance profiles of node role"  aws iam list-instance-profiles-for-role --role-name "KarpenterNodeRole-${C}" --query 'InstanceProfiles[].InstanceProfileName' --output text
check "Running FIS experiments"         aws fis list-experiments --query "experiments[?state.status=='running' || state.status=='initiating'].id" --output text
if [ "${1:-}" = "--all" ]; then
  check "ECR repository"                aws ecr describe-repositories --repository-names "${C}/spot-demo" --query 'repositories[].repositoryName' --output text
  # Only the Terraform budgets (spotguard-tf-*): console budgets are kept on purpose
  check "Terraform budgets"             aws budgets describe-budgets --account-id "${AWS_ACCOUNT_ID}" --query "Budgets[?starts_with(BudgetName,'${C}-tf-')].BudgetName" --output text
  check "Anything tagged project (tagging API, may lag a few minutes)" aws resourcegroupstaggingapi get-resources --tag-filters "Key=project,Values=${PROJECT_TAG:-spotguard}" --query 'ResourceTagMappingList[].ResourceARN' --output text
fi
echo "-- Info (not counted): active instances in the region, all projects of the account: $(aws ec2 describe-instances --filters "${ACTIVE}" --query 'length(Reservations[].Instances[])' --output text 2>/dev/null)"

if [ "${LEFT}" -eq 0 ]; then
  echo "RESULT: nothing left. ✅"
  exit 0
fi
echo "RESULT: ${LEFT} categor$([ "${LEFT}" -eq 1 ] && echo y || echo ies) left. ❌  Do not end the session."
exit 1
