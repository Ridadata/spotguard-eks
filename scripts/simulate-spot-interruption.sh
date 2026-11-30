#!/usr/bin/env bash
# Test T2 — Simule l'avis d'interruption Spot d'un nœud Karpenter, SANS AWS FIS.
# On dépose dans la file SQS de Karpenter le message exact qu'EventBridge y dépose lors d'une
# vraie interruption ("EC2 Spot Instance Interruption Warning"). Karpenter réagit comme en réel :
# cordon + drain du nœud, nouveau nœud lancé en parallèle, puis terminaison de l'instance.
# Usage : ./scripts/simulate-spot-interruption.sh [NOM_DU_NOEUD]
set -euo pipefail
: "${CLUSTER_NAME:?lancez avant : source ./env.sh}"

NODE="${1:-$(kubectl get nodes -l karpenter.sh/capacity-type=spot -o jsonpath='{.items[0].metadata.name}')}"
[ -n "${NODE}" ] || { echo "Aucun nœud Spot Karpenter trouvé."; exit 1; }
INSTANCE_ID="$(kubectl get node "${NODE}" -o jsonpath='{.spec.providerID}' | awk -F/ '{print $NF}')"
QUEUE_URL="$(aws sqs get-queue-url --queue-name "${CLUSTER_NAME}" --query QueueUrl --output text)"
NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

BODY=$(cat <<EOF
{"version":"0","id":"simulation-$(date +%s)","detail-type":"EC2 Spot Instance Interruption Warning","source":"aws.ec2","account":"${AWS_ACCOUNT_ID}","time":"${NOW}","region":"${AWS_DEFAULT_REGION}","resources":["arn:aws:ec2:${AWS_DEFAULT_REGION}:${AWS_ACCOUNT_ID}:instance/${INSTANCE_ID}"],"detail":{"instance-id":"${INSTANCE_ID}","instance-action":"terminate"}}
EOF
)

echo "$(date -u +%H:%M:%S) UTC — interruption simulée du nœud ${NODE} (instance ${INSTANCE_ID})"
aws sqs send-message --queue-url "${QUEUE_URL}" --message-body "${BODY}" --query MessageId --output text
echo "Observez : kubectl get nodes -w  |  kubectl -n demo logs -f prober  |  journaux Karpenter"
