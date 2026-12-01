#!/usr/bin/env bash
# Phase 4 — Karpenter controller (Helm) + EC2NodeClass + Spot / On-Demand NodePools.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
require_aws
require_kube
: "${ALIAS_VERSION:?AMI alias version missing: run 'source ./env.sh' first}"

# A Pending pod without a nodeSelector would make Karpenter launch a Spot node for it and use the Spot budget.
PENDING="$(kubectl get pods -A --field-selector=status.phase=Pending -o name)"
if [ -n "${PENDING}" ]; then
  echo "WARNING: Pending pods found. Once Karpenter runs, they may trigger a (billed) node:"
  echo "${PENDING}"
  confirm "Install Karpenter anyway?"
fi

# Spot service-linked role (once per account; "already exists" is expected)
aws iam create-service-linked-role --aws-service-name spot.amazonaws.com >/dev/null 2>&1 || true

# Anonymous chart pull from the ECR Public Gallery
helm registry logout public.ecr.aws >/dev/null 2>&1 || true

helm upgrade --install karpenter oci://public.ecr.aws/karpenter/karpenter \
  --version "${KARPENTER_VERSION}" \
  --namespace "${KARPENTER_NAMESPACE}" --create-namespace \
  --set "settings.clusterName=${CLUSTER_NAME}" \
  --set "settings.interruptionQueue=${CLUSTER_NAME}" \
  --set "settings.enableZonalShift=${ENABLE_ZONAL_SHIFT}" \
  --set replicas=1 \
  --set controller.resources.requests.cpu=500m \
  --set controller.resources.requests.memory=768Mi \
  --set controller.resources.limits.cpu=1 \
  --set controller.resources.limits.memory=1Gi \
  --set serviceMonitor.enabled=true \
  --wait

# shellcheck disable=SC2016  # literal list of the variables envsubst may replace
envsubst '${CLUSTER_NAME} ${ALIAS_VERSION}' < karpenter/nodepools.yaml | kubectl apply -f -
kubectl get ec2nodeclasses,nodepools
