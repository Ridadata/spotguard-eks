#!/usr/bin/env bash
# Phase 3 — Prometheus + Grafana (kube-prometheus-stack) et tableaux de bord.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${KARPENTER_VERSION:?lancez avant : source ./env.sh}"

helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null 2>&1 || true
helm repo update
helm upgrade --install kps prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace \
  --values monitoring/kps-values.yaml --wait --timeout 15m

# Tableaux de bord : Karpenter (officiels, version figée) + "Spot vs On-Demand" du projet
BASE="https://raw.githubusercontent.com/aws/karpenter-provider-aws/v${KARPENTER_VERSION}/website/content/en/preview/getting-started/getting-started-with-karpenter"
curl -fsSL -o monitoring/karpenter-capacity-dashboard.json "${BASE}/karpenter-capacity-dashboard.json"
curl -fsSL -o monitoring/karpenter-performance-dashboard.json "${BASE}/karpenter-performance-dashboard.json"
python3 monitoring/gen_dashboard.py monitoring/dashboard-spot.json

for f in monitoring/karpenter-capacity-dashboard.json monitoring/karpenter-performance-dashboard.json monitoring/dashboard-spot.json; do
  name="grafana-$(basename "${f}" .json)"
  kubectl -n monitoring create configmap "${name}" --from-file="${f}" --dry-run=client -o yaml | kubectl apply -f -
  kubectl -n monitoring label configmap "${name}" grafana_dashboard=1 --overwrite
done

echo "Utilisateur Grafana : admin — mot de passe :"
kubectl -n monitoring get secret kps-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo
echo "Accès : kubectl -n monitoring port-forward svc/kps-grafana 3000:80   puis http://localhost:3000"
