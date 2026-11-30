#!/usr/bin/env bash
# Test T4 — Perte BRUTALE d'un nœud (aucun préavis) : on termine directement l'instance EC2.
# Sert de point de comparaison avec T2/T3, où le préavis de 2 minutes est exploité.
# Usage : ./scripts/terminate-node.sh [NOM_DU_NOEUD]
set -euo pipefail

NODE="${1:-$(kubectl get nodes -l karpenter.sh/capacity-type=spot -o jsonpath='{.items[0].metadata.name}')}"
[ -n "${NODE}" ] || { echo "Aucun nœud Spot Karpenter trouvé."; exit 1; }
INSTANCE_ID="$(kubectl get node "${NODE}" -o jsonpath='{.spec.providerID}' | awk -F/ '{print $NF}')"

echo "$(date -u +%H:%M:%S) UTC — terminaison brutale de ${NODE} (${INSTANCE_ID})"
aws ec2 terminate-instances --instance-ids "${INSTANCE_ID}" \
  --query 'TerminatingInstances[0].CurrentState.Name' --output text
