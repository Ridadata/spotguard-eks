#!/usr/bin/env bash
# Phase 4 — Contrôleur Karpenter (Helm) + EC2NodeClass + NodePools Spot / On-Demand.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${CLUSTER_NAME:?lancez avant : source ./env.sh}"

# Rôle lié au service Spot (une seule fois par compte ; l'erreur "already exists" est normale)
aws iam create-service-linked-role --aws-service-name spot.amazonaws.com >/dev/null 2>&1 || true

# Téléchargement anonyme du chart depuis la galerie publique ECR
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

envsubst '${CLUSTER_NAME} ${ALIAS_VERSION}' < karpenter/nodepools.yaml | kubectl apply -f -
kubectl get ec2nodeclasses,nodepools
