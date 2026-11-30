#!/usr/bin/env bash
# Phase 2 — Infrastructure Karpenter (CloudFormation) puis cluster EKS (eksctl). Durée : ~20 min.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${CLUSTER_NAME:?lancez avant : source ./env.sh}"

echo "1/3 Pile CloudFormation Karpenter : rôles IAM, file SQS d'interruption, règles EventBridge…"
curl -fsSL "https://raw.githubusercontent.com/aws/karpenter-provider-aws/v${KARPENTER_VERSION}/website/content/en/preview/getting-started/getting-started-with-karpenter/cloudformation.yaml" \
  > "${TEMPOUT}"
aws cloudformation deploy \
  --stack-name "Karpenter-${CLUSTER_NAME}" \
  --template-file "${TEMPOUT}" \
  --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides "ClusterName=${CLUSTER_NAME}"

echo "2/3 Création du cluster EKS (15 à 20 min)…"
envsubst '${CLUSTER_NAME} ${AWS_DEFAULT_REGION} ${K8S_VERSION} ${KARPENTER_NAMESPACE} ${AWS_PARTITION} ${AWS_ACCOUNT_ID} ${ENABLE_ZONAL_SHIFT}' \
  < cluster/cluster.yaml > cluster/cluster.rendered.yaml
eksctl create cluster -f cluster/cluster.rendered.yaml

echo "3/3 Vérification"
kubectl get nodes -L role,eks.amazonaws.com/capacityType,node.kubernetes.io/instance-type,topology.kubernetes.io/zone
kubectl get pods -A
