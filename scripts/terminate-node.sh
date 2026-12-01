#!/usr/bin/env bash
# Test T4 — BRUTAL loss of a node (no notice): terminates the EC2 instance directly.
# Baseline for T2/T3, where the 2-minute notice is used.
# Usage: ./scripts/terminate-node.sh [NODE_NAME]      (ASSUME_YES=1 skips the confirmation)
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

# Shared account: only ever terminate an instance that belongs to OUR cluster.
OWNER="$(aws ec2 describe-instances --instance-ids "${INSTANCE_ID}" \
  --query "Reservations[0].Instances[0].Tags[?Key=='kubernetes.io/cluster/${CLUSTER_NAME}'].Value | [0]" --output text)"
[ "${OWNER}" = "owned" ] || die "refusing: ${INSTANCE_ID} does not belong to cluster ${CLUSTER_NAME}"
confirm "Terminate ${INSTANCE_ID} (${NODE}) now, without notice?"

NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "t0=${NOW} — brutal termination of ${NODE} (${INSTANCE_ID})"
aws ec2 terminate-instances --instance-ids "${INSTANCE_ID}" \
  --query 'TerminatingInstances[0].CurrentState.Name' --output text
echo "Report (once the replacement is done):  ./scripts/availability-report.sh ${NOW}"
