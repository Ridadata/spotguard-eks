#!/usr/bin/env bash
# Phase 3 — Prometheus + Grafana (kube-prometheus-stack, pinned version) and dashboards.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
require_aws
require_kube
: "${KPS_VERSION:?run 'source ./env.sh' first}"

helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null 2>&1 || true
helm repo update prometheus-community
helm upgrade --install kps prometheus-community/kube-prometheus-stack \
  --version "${KPS_VERSION}" \
  --namespace monitoring --create-namespace \
  --values monitoring/kps-values.yaml --wait --timeout 15m

# Dashboards: official Karpenter ones (pinned to the Karpenter version) + the project's "Spot vs On-Demand"
BASE="https://raw.githubusercontent.com/aws/karpenter-provider-aws/v${KARPENTER_VERSION}/website/content/en/preview/getting-started/getting-started-with-karpenter"
curl -fsSL -o monitoring/karpenter-capacity-dashboard.json "${BASE}/karpenter-capacity-dashboard.json"
curl -fsSL -o monitoring/karpenter-performance-dashboard.json "${BASE}/karpenter-performance-dashboard.json"
python3 monitoring/gen_dashboard.py monitoring/dashboard-spot.json

for f in monitoring/karpenter-capacity-dashboard.json monitoring/karpenter-performance-dashboard.json monitoring/dashboard-spot.json; do
  name="grafana-$(basename "${f}" .json)"
  kubectl -n monitoring create configmap "${name}" --from-file="${f}" --dry-run=client -o yaml | kubectl apply -f -
  kubectl -n monitoring label configmap "${name}" grafana_dashboard=1 --overwrite
done

echo "Grafana: kubectl -n monitoring port-forward svc/kps-grafana 3000:80   then http://localhost:3000 (user: admin)"
echo "Password (do not show it on screen while recording):"
echo "  kubectl -n monitoring get secret kps-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo"
