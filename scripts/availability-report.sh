#!/usr/bin/env bash
# Availability measured by the probe (pod "prober") over a time window.
# Usage: ./scripts/availability-report.sh [WINDOW | START]
#   WINDOW  relative duration: 10m, 30m, 1h ... (default 15m)
#   START   RFC 3339 UTC time, e.g. the t0 printed by the test scripts (2026-12-05T14:03:00Z):
#           anchors the measurement at the start of the test instead of diluting it with steady state.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
CLUSTER_NAME="${CLUSTER_NAME:-spot-k8s-ensah}"
require_kube

SINCE="${1:-15m}"
case "${SINCE}" in
  *T*Z) SINCE_FLAG="--since-time=${SINCE}" ;;
  *)    SINCE_FLAG="--since=${SINCE}" ;;
esac
mkdir -p results
LOG="results/prober-$(date +%Y%m%d-%H%M%S).log"
kubectl -n demo logs prober "${SINCE_FLAG}" > "${LOG}"

OK=$(grep -c ' OK ' "${LOG}" || true)
KO=$(grep -c ' FAIL' "${LOG}" || true)
TOTAL=$((OK + KO))
[ "${TOTAL}" -gt 0 ] || die "no measurement in ${LOG}"

awk -v ok="${OK}" -v ko="${KO}" -v t="${TOTAL}" \
  'BEGIN { printf "Requests: %d | succeeded: %d | failed: %d | availability: %.2f %%\n", t, ok, ko, 100 * ok / t }'
if [ "${KO}" -gt 0 ]; then
  echo "First failure: $(grep ' FAIL' "${LOG}" | head -1 | cut -d' ' -f1) UTC — last: $(grep ' FAIL' "${LOG}" | tail -1 | cut -d' ' -f1) UTC"
fi
echo "Answers by node capacity type:"
{ grep ' OK ' "${LOG}" | grep -o 'capacity=[a-z-]*' | sort | uniq -c; } || true
echo "Answers by node:"
{ grep ' OK ' "${LOG}" | grep -o 'node=[^ ]*' | sort | uniq -c; } || true
echo "Raw log: ${LOG}"
