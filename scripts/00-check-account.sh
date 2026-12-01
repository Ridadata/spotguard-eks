#!/usr/bin/env bash
# Day-1 READ-ONLY account check: identity, vCPU quotas, Spot permission (dry run), name collisions.
# Nothing is created. Works before env.local.sh exists:
#   export AWS_PROFILE=ensah && ./scripts/00-check-account.sh
set -uo pipefail
REGION="${AWS_DEFAULT_REGION:-us-east-1}"
C="${CLUSTER_NAME:-spot-k8s-ensah}"
export AWS_PROFILE="${AWS_PROFILE:-ensah}"

show() {  # show "label" command... : prints the output, or "(none)"
  local label="$1" out; shift
  out="$("$@" 2>/dev/null | tr '\t' ' ' | grep -vE '^\s*(None)?\s*$')"
  printf '  %-36s %s\n' "${label}" "${out:-(none)}"
}

echo "== AWS identity (profile ${AWS_PROFILE})"
if ! read -r ACCOUNT ARN < <(aws sts get-caller-identity --query '[Account,Arn]' --output text 2>/dev/null); then
  echo "ERROR: no usable credentials for profile ${AWS_PROFILE} (aws configure --profile ${AWS_PROFILE})"
  exit 1
fi
case "${ARN}" in
  *:root) echo "ERROR: root credentials detected — use your own IAM user"; exit 1 ;;
esac
echo "  Account ${ACCOUNT} — identity ${ARN##*:}"
if [ -z "${EXPECTED_ACCOUNT_ID:-}" ]; then
  echo "  -> Confirm with the owner that this is THEIR account, then add to env.local.sh:"
  echo "     export EXPECTED_ACCOUNT_ID=\"${ACCOUNT}\""
elif [ "${ACCOUNT}" != "${EXPECTED_ACCOUNT_ID}" ]; then
  echo "ERROR: account ${ACCOUNT} does not match EXPECTED_ACCOUNT_ID"
  exit 1
fi

echo "== EC2 vCPU quotas in ${REGION}"
for code in L-1216C47A L-34B43A08; do   # On-Demand standard | Spot standard
  aws service-quotas get-service-quota --region "${REGION}" --service-code ec2 --quota-code "${code}" \
    --query 'Quota.[QuotaName,Value]' --output text | sed 's/^/  /'
done
echo "  Needed with the default design: On-Demand >= 4 (system 2 + fallback 2), Spot >= 4 (2 x .large)"

echo "== Dry run: may this account launch Spot instances?"
AMI=$(aws ssm get-parameter --region "${REGION}" \
  --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
  --query Parameter.Value --output text)
OUT=$(aws ec2 run-instances --region "${REGION}" --dry-run --image-id "${AMI}" \
  --instance-type t3.micro --instance-market-options 'MarketType=spot' 2>&1)
if grep -q "DryRunOperation" <<<"${OUT}"; then
  echo "  OK: Spot instances are allowed on this account."
elif grep -qiE "VPCIdNotSpecified|default VPC" <<<"${OUT}"; then
  echo "  INCONCLUSIVE: no default VPC in ${REGION} for the dry run (not a blocker: eksctl creates its own VPC)."
else
  echo "  WARNING: Spot launch refused:"
  while IFS= read -r line; do printf '    %s\n' "${line}"; done <<<"${OUT}"
  echo "  -> 'explicit deny' / 'service control policy' means a Free-plan account: the owner must upgrade"
  echo "     to the Paid plan (Console > Billing > Upgrade plan)."
fi

echo "== Name collisions (everything must be '(none)')"
show "EKS cluster ${C}"            aws eks list-clusters --region "${REGION}" --query "clusters[?@=='${C}']" --output text
show "CloudFormation stacks"        aws cloudformation list-stacks --region "${REGION}" --query "StackSummaries[?StackStatus!='DELETE_COMPLETE' && (starts_with(StackName,'eksctl-${C}-') || StackName=='Karpenter-${C}')].[StackName,StackStatus]" --output text
show "ECR repository"               aws ecr describe-repositories --region "${REGION}" --query "repositories[?repositoryName=='${C}/spot-demo'].repositoryName" --output text
show "IAM roles"                    aws iam list-roles --query "Roles[?RoleName=='KarpenterNodeRole-${C}' || RoleName=='${C}-karpenter' || RoleName=='${C}-fis-spot'].RoleName" --output text
show "IAM policies"                 aws iam list-policies --scope Local --query "Policies[?ends_with(PolicyName,'-${C}')].PolicyName" --output text
show "SQS queue"                    aws sqs list-queues --region "${REGION}" --queue-name-prefix "${C}" --query QueueUrls --output text

echo "== Capacity and access"
echo "  VPCs in ${REGION}: $(aws ec2 describe-vpcs --region "${REGION}" --query 'length(Vpcs)' --output text) (eksctl needs 1 free slot; default limit 5)"
if aws iam get-role --role-name AWSServiceRoleForEC2Spot >/dev/null 2>&1; then
  echo "  Spot service-linked role: present"
else
  echo "  Spot service-linked role: absent (scripts/30-install-karpenter.sh creates it)"
fi
if aws budgets describe-budgets --account-id "${ACCOUNT}" --query 'length(Budgets)' --output text >/dev/null 2>&1; then
  echo "  Billing access for IAM users: OK (budgets readable)"
else
  echo "  Billing access for IAM users: DENIED -> the owner must enable 'IAM user and role access to Billing information'"
fi
