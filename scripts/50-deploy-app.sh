#!/usr/bin/env bash
# Phase 5b — Deploy the application and the availability probe (this is test T1).
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
require_aws
require_kube
: "${IMAGE_TAG:?run 'source ./env.sh' first}"

ECR_REPO="$(aws ecr describe-repositories --repository-names "${CLUSTER_NAME}/spot-demo" \
  --query 'repositories[0].repositoryUri' --output text)" || die "ECR repository not found: run 'make tf-apply' first"
export ECR_REPO

kubectl apply -f k8s/00-namespace.yaml -f k8s/10-rbac.yaml
# shellcheck disable=SC2016  # literal list of the variables envsubst may replace
envsubst '${ECR_REPO} ${IMAGE_TAG}' < k8s/20-deployment.yaml | kubectl apply -f -
kubectl apply -f k8s/30-service.yaml -f k8s/40-pdb.yaml -f k8s/50-podmonitor.yaml \
              -f k8s/60-prober.yaml -f k8s/80-inflate.yaml -f k8s/90-load.yaml

echo "Waiting for the pods (Karpenter creates the Spot nodes: ~1 to 2 min)..."
kubectl -n demo rollout status deploy/spot-demo --timeout=10m
kubectl -n demo get pods -o wide
kubectl get nodes -L karpenter.sh/nodepool,karpenter.sh/capacity-type,node.kubernetes.io/instance-type,topology.kubernetes.io/zone
kubectl get nodeclaims -o wide
