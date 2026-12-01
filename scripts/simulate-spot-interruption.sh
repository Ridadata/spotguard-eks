#!/usr/bin/env bash
# Test T2 — Simulates the Spot interruption notice of a Karpenter node, WITHOUT AWS FIS.
# Puts into Karpenter's SQS queue the exact message EventBridge delivers during a real interruption
# ("EC2 Spot Instance Interruption Warning"). Karpenter reacts as for real: taint + drain,
# replacement node launched in parallel, then termination of the instance.
# Usage: ./scripts/simulate-spot-interruption.sh [NODE_NAME]
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
require_aws
require_kube

NODE="${1:-$(first_spot_node)}"
[ -n "${NODE}" ] || die "no Karpenter Spot node found"
INSTANCE_ID="$(kubectl get node "${NODE}" -o jsonpath='{.spec.providerID}' | awk -F/ '{print $NF}')"
[ -n "${INSTANCE_ID}" ] || die "no instance ID found for node ${NODE}"
QUEUE_URL="$(aws sqs get-queue-url --queue-name "${CLUSTER_NAME}" --query QueueUrl --output text)"
NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

BODY=$(cat <<EOF
{"version":"0","id":"simulation-$(date +%s)","detail-type":"EC2 Spot Instance Interruption Warning","source":"aws.ec2","account":"${AWS_ACCOUNT_ID}","time":"${NOW}","region":"${AWS_DEFAULT_REGION}","resources":["arn:aws:ec2:${AWS_DEFAULT_REGION}:${AWS_ACCOUNT_ID}:instance/${INSTANCE_ID}"],"detail":{"instance-id":"${INSTANCE_ID}","instance-action":"terminate"}}
EOF
)

echo "t0=${NOW} — simulated interruption of node ${NODE} (instance ${INSTANCE_ID})"
aws sqs send-message --queue-url "${QUEUE_URL}" --message-body "${BODY}" --query MessageId --output text
echo "Watch:  kubectl get nodes -w  |  kubectl -n demo logs -f prober  |  Karpenter logs"
echo "Report (once the replacement is done):  ./scripts/availability-report.sh ${NOW}"
