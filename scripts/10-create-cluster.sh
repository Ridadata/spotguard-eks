#!/usr/bin/env bash
# Phase 2 — Karpenter infrastructure (CloudFormation), then the EKS cluster (eksctl). ~20 min.
# BILLING STARTS HERE (~0.28 $/h with the full stack): end every session with ./scripts/99-cleanup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
require_aws

if aws eks describe-cluster --name "${CLUSTER_NAME}" >/dev/null 2>&1; then
  die "cluster ${CLUSTER_NAME} already exists (aws eks update-kubeconfig --name ${CLUSTER_NAME})"
fi
confirm "Create EKS cluster ${CLUSTER_NAME} in ${AWS_DEFAULT_REGION}? Billing starts now."

echo "1/3 Karpenter CloudFormation stack: IAM roles, interruption SQS queue, EventBridge rules..."
curl -fsSL "https://raw.githubusercontent.com/aws/karpenter-provider-aws/v${KARPENTER_VERSION}/website/content/en/preview/getting-started/getting-started-with-karpenter/cloudformation.yaml" \
  > "${TEMPOUT}"
aws cloudformation deploy \
  --stack-name "Karpenter-${CLUSTER_NAME}" \
  --template-file "${TEMPOUT}" \
  --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides "ClusterName=${CLUSTER_NAME}" \
  --tags "project=${PROJECT_TAG:-ensah-spot-k8s}"

echo "2/3 Creating the EKS cluster (15 to 20 min)..."
# shellcheck disable=SC2016  # literal list of the variables envsubst may replace
envsubst '${CLUSTER_NAME} ${AWS_DEFAULT_REGION} ${K8S_VERSION} ${KARPENTER_NAMESPACE} ${AWS_PARTITION} ${AWS_ACCOUNT_ID} ${ENABLE_ZONAL_SHIFT}' \
  < cluster/cluster.yaml > cluster/cluster.rendered.yaml
eksctl create cluster -f cluster/cluster.rendered.yaml

echo "3/3 Checks"
kubectl get nodes -L role,eks.amazonaws.com/capacityType,node.kubernetes.io/instance-type,topology.kubernetes.io/zone
kubectl get pods -A
echo "Reminder: the cluster is billing. End the session with ./scripts/99-cleanup.sh"
