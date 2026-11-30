#!/usr/bin/env bash
# Test T3 — VRAIE interruption Spot avec AWS FIS (modèle créé par Terraform, Paid plan requis).
# EC2 envoie une recommandation de rééquilibrage + l'avis d'interruption, puis reprend l'instance 2 min après.
set -euo pipefail
cd "$(dirname "$0")/.."

TEMPLATE_ID="$(terraform -chdir=terraform output -raw fis_template_id)"
[ -n "${TEMPLATE_ID}" ] || { echo "Modèle FIS absent (enable_fis = false)."; exit 1; }

EXP_ID="$(aws fis start-experiment --experiment-template-id "${TEMPLATE_ID}" --query 'experiment.id' --output text)"
echo "$(date -u +%H:%M:%S) UTC — expérience FIS ${EXP_ID} lancée"
for _ in $(seq 1 40); do
  STATUS="$(aws fis get-experiment --id "${EXP_ID}" --query 'experiment.state.status' --output text)"
  echo "$(date -u +%H:%M:%S) état FIS : ${STATUS}"
  case "${STATUS}" in completed|stopped|failed) break ;; esac
  sleep 10
done
aws fis get-experiment --id "${EXP_ID}" --query 'experiment.state' --output table
