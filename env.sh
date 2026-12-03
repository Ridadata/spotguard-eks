# shellcheck shell=bash
# env.sh — shared project variables and identity guard.
# Usage (in EVERY new terminal, from the repository root):  source ./env.sh
# Personal, unversioned values (EXPECTED_ACCOUNT_ID, another profile name) live in env.local.sh:
#   make env-local    # once, after `aws login`: writes it from STS (see docs/setup.md)

if [ "${BASH_SOURCE[0]}" = "${0}" ]; then
  echo "Source this file instead of running it: source ./env.sh" >&2
  exit 1
fi

# Project profile, never the default one. "ensah" is a credential_process profile fed by
# `aws login --profile ensah-login` (temporary credentials, no access keys): see docs/setup.md.
export AWS_PROFILE="ensah"
if [ -f ./env.local.sh ]; then
  # shellcheck source=/dev/null
  . ./env.local.sh
fi

export AWS_DEFAULT_REGION="us-east-1"   # cheapest region, with the most Spot capacity
export AWS_PARTITION="aws"
export CLUSTER_NAME="spotguard"         # short: used to name IAM roles, the SQS queue and CloudFormation stacks
export K8S_VERSION="1.36"               # EKS version (standard support), supported by Karpenter >= 1.13
export KARPENTER_NAMESPACE="kube-system"
export KARPENTER_VERSION="1.15.3"       # check the latest release on https://karpenter.sh
export KPS_VERSION="94.3.0"             # kube-prometheus-stack Helm chart (pinned)
export ENABLE_ZONAL_SHIFT="true"
export IMAGE_TAG="1.0.0"
export PROJECT_TAG="spotguard"          # value of the "project" cost allocation tag

# Identity guard: right profile, right account, never root.
if ! _ident="$(aws sts get-caller-identity --query '[Account,Arn]' --output text 2>/dev/null)"; then
  echo "ERROR: AWS profile '${AWS_PROFILE}' is not usable (session expired? run: aws login --profile ensah-login --remote)" >&2
  return 1
fi
read -r AWS_ACCOUNT_ID _arn <<<"${_ident}"
export AWS_ACCOUNT_ID
case "${_arn}" in
  *:root)
    echo "ERROR: root credentials are not allowed" >&2
    return 1 ;;
esac
if [ "${AWS_ACCOUNT_ID}" != "${EXPECTED_ACCOUNT_ID:-}" ]; then
  echo "ERROR: account ****${AWS_ACCOUNT_ID: -4} does not match EXPECTED_ACCOUNT_ID (run 'make env-local' once, or check AWS_PROFILE)" >&2
  return 1
fi
unset _ident _arn
# Same guard for Terraform: the AWS provider refuses any other account (allowed_account_ids).
export TF_VAR_expected_account_id="${EXPECTED_ACCOUNT_ID}"

TEMPOUT="${TEMPOUT:-$(mktemp)}"
export TEMPOUT
# Pinned EKS AL2023 AMI version: stops Karpenter from replacing the nodes ("drift")
# every time a new AMI is published during the project.
ALIAS_VERSION="$(aws ssm get-parameter --name "/aws/service/eks/optimized-ami/${K8S_VERSION}/amazon-linux-2023/x86_64/standard/recommended/image_id" --query Parameter.Value | xargs aws ec2 describe-images --query 'Images[0].Name' --image-ids | sed -E 's/^.*(v[[:digit:]]+).*$/\1/')"
export ALIAS_VERSION
if [ -z "${ALIAS_VERSION}" ]; then
  echo "ERROR: could not resolve the EKS AL2023 AMI version" >&2
  return 1
fi

echo "Profile=${AWS_PROFILE}  Account=****${AWS_ACCOUNT_ID: -4}  Region=${AWS_DEFAULT_REGION}  Cluster=${CLUSTER_NAME}"
echo "K8s=${K8S_VERSION}  Karpenter=${KARPENTER_VERSION}  kube-prometheus-stack=${KPS_VERSION}  AMI=al2023@${ALIAS_VERSION}"
