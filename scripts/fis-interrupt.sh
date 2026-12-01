#!/usr/bin/env bash
# Test T3 — REAL Spot interruption with AWS FIS (template created by Terraform, Paid plan required).
# EC2 sends a rebalance recommendation + the interruption notice, then reclaims the instance 2 min later.
# Cost: ~0.10 $ per action-minute. Usage: ./scripts/fis-interrupt.sh   (ASSUME_YES=1 skips the confirmation)
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
require_aws

# Looked up by tag, so it works without the local Terraform state
TEMPLATE_ID="$(aws fis list-experiment-templates \
  --query "experimentTemplates[?tags.Name=='${CLUSTER_NAME}-spot-interruption'].id | [0]" --output text)"
if [ -z "${TEMPLATE_ID}" ] || [ "${TEMPLATE_ID}" = "None" ]; then
  die "FIS template not found (terraform apply with enable_fis = true)"
fi
confirm "Start FIS experiment ${TEMPLATE_ID} (real Spot interruption of 1 node)?"

NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
EXP_ID="$(aws fis start-experiment --experiment-template-id "${TEMPLATE_ID}" \
  --tags "project=${PROJECT_TAG:-ensah-spot-k8s}" --query 'experiment.id' --output text)"
echo "t0=${NOW} — FIS experiment ${EXP_ID} started"
for _ in $(seq 1 40); do
  STATUS="$(aws fis get-experiment --id "${EXP_ID}" --query 'experiment.state.status' --output text)"
  echo "$(date -u +%H:%M:%S) FIS state: ${STATUS}"
  case "${STATUS}" in completed|stopped|failed) break ;; esac
  sleep 10
done
aws fis get-experiment --id "${EXP_ID}" --query 'experiment.state' --output table
echo "Report:  ./scripts/availability-report.sh ${NOW}"
