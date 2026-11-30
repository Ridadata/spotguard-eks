#!/usr/bin/env bash
# Phase 5b — Déploiement de l'application et de la sonde de disponibilité.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${IMAGE_TAG:?lancez avant : source ./env.sh}"

export ECR_REPO="$(terraform -chdir=terraform output -raw ecr_repository_url)"
kubectl apply -f k8s/00-namespace.yaml -f k8s/10-rbac.yaml
envsubst '${ECR_REPO} ${IMAGE_TAG}' < k8s/20-deployment.yaml | kubectl apply -f -
kubectl apply -f k8s/30-service.yaml -f k8s/40-pdb.yaml -f k8s/50-podmonitor.yaml \
              -f k8s/60-prober.yaml -f k8s/80-inflate.yaml -f k8s/90-load.yaml

echo "Attente des pods (Karpenter crée les nœuds Spot : ~1 à 2 min)…"
kubectl -n demo rollout status deploy/spot-demo --timeout=10m
kubectl -n demo get pods -o wide
kubectl get nodes -L karpenter.sh/nodepool,karpenter.sh/capacity-type,node.kubernetes.io/instance-type,topology.kubernetes.io/zone
