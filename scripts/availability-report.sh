#!/usr/bin/env bash
# Disponibilité mesurée par la sonde (pod "prober") sur une fenêtre de temps.
# Usage : ./scripts/availability-report.sh [durée]   ex. 10m, 30m, 1h  (défaut : 15m)
set -euo pipefail
cd "$(dirname "$0")/.."
SINCE="${1:-15m}"
mkdir -p results
LOG="results/prober-$(date +%Y%m%d-%H%M%S).log"
kubectl -n demo logs prober --since="${SINCE}" > "${LOG}"

OK=$(grep -c ' OK ' "${LOG}" || true)
KO=$(grep -c ' ERREUR' "${LOG}" || true)
TOTAL=$((OK + KO))
[ "${TOTAL}" -gt 0 ] || { echo "Aucune mesure dans ${LOG}"; exit 1; }

awk -v ok="${OK}" -v ko="${KO}" -v t="${TOTAL}" \
  'BEGIN { printf "Requêtes : %d | succès : %d | échecs : %d | disponibilité : %.2f %%\n", t, ok, ko, 100 * ok / t }'
if [ "${KO}" -gt 0 ]; then
  echo "Première erreur : $(grep ' ERREUR' "${LOG}" | head -1 | cut -d' ' -f1) UTC — dernière : $(grep ' ERREUR' "${LOG}" | tail -1 | cut -d' ' -f1) UTC"
fi
echo "Réponses par type de capacité :"
{ grep ' OK ' "${LOG}" | grep -o 'capacity=[a-z-]*' | sort | uniq -c; } || true
echo "Réponses par nœud :"
{ grep ' OK ' "${LOG}" | grep -o 'node=[^ ]*' | sort | uniq -c; } || true
echo "Journal brut : ${LOG}"
