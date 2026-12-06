#!/usr/bin/env bash
# READ-ONLY observation helpers for test sessions (kubectl get/logs only: nothing is created or changed).
# Output files go to results/ (ignored by Git).
#   ./scripts/observe.sh state                 nodes, NodeClaims, spot-demo readiness, Pending pods, last probe lines
#   ./scripts/observe.sh gate                  steady state? (all NodeClaims Ready, 6/6 pods, probe only OK for 60 s)
#   ./scripts/observe.sh nctimes               NodeClaim type, capacity, zone, created and Ready timestamps
#   ./scripts/observe.sh capture NAME          events, NodeClaims, nodes and pods to results/*-NAME.txt (events expire after ~1 h)
#   ./scripts/observe.sh watch NAME [SECONDS]  timestamped node / NodeClaim / pod watchers to results/watch-*-NAME.log
#   ./scripts/observe.sh window [MIN_S]        wait until steady with no NodeClaim change for 180 s (cap 15 min)
#   ./scripts/observe.sh stopwatch             stop the watchers
#   ./scripts/observe.sh panes                 4 tmux panes for screen recordings: nodes | probe, Karpenter decisions, NodeClaims + HPA
#   ./scripts/observe.sh karpenter-log         follow Karpenter's interruption / launch / consolidation decisions (one line each)
#   ./scripts/observe.sh nchpa                 NodeClaims, HPA and Pending spot-demo pods (used by `panes`)
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
CLUSTER_NAME="${CLUSTER_NAME:-spotguard}"
require_kube
mkdir -p results
L='-L karpenter.sh/capacity-type,karpenter.sh/nodepool,node.kubernetes.io/instance-type,topology.kubernetes.io/zone'
ts() { while IFS= read -r l; do printf '%s %s\n' "$(date -u +%H:%M:%S)" "$l"; done; }

gate() {
  local notready ready logs fails oks spot od
  notready=$(kubectl get nodeclaims -o json | jq '[.items[] | select(((.status.conditions // []) | map(select(.type=="Ready" and .status=="True")) | length) == 0 or .metadata.deletionTimestamp != null)] | length')
  ready=$(kubectl -n demo get deploy spot-demo -o jsonpath='{.status.readyReplicas}')
  logs=$(kubectl -n demo logs prober --since=60s)
  fails=$(grep -c ' FAIL' <<<"${logs}"); oks=$(grep -c ' OK ' <<<"${logs}")
  spot=$(kubectl get nodes -l karpenter.sh/capacity-type=spot --no-headers 2>/dev/null | wc -l)
  od=$(kubectl get nodes -l karpenter.sh/capacity-type=on-demand --no-headers 2>/dev/null | wc -l)
  echo "gate $(date -u +%H:%M:%S): nodeclaims-not-ready=${notready} spot-demo=${ready:-0}/6 probe-60s ok=${oks} fail=${fails} spot-nodes=${spot} on-demand-nodes=${od}"
  if [ "${notready}" = 0 ] && [ "${ready:-0}" = 6 ] && [ "${fails}" = 0 ] && [ "${oks}" -ge 60 ]; then echo STEADY; else echo "NOT STEADY"; fi
}

case "${1:-state}" in
  state)
    # shellcheck disable=SC2086  # $L holds several flags on purpose
    kubectl get nodes ${L} --no-headers
    kubectl get nodeclaims -o wide --no-headers 2>/dev/null
    echo "spot-demo ready: $(kubectl -n demo get deploy spot-demo -o jsonpath='{.status.readyReplicas}/{.spec.replicas}' 2>/dev/null)"
    echo "pending pods (all namespaces): $(kubectl get pods -A --field-selector=status.phase=Pending --no-headers 2>/dev/null | wc -l)"
    kubectl -n demo logs prober --tail=2 2>/dev/null ;;
  gate) gate ;;
  nctimes)
    kubectl get nodeclaims -o jsonpath='{range .items[*]}{.metadata.name}{" type="}{.metadata.labels.node\.kubernetes\.io/instance-type}{" capacity="}{.metadata.labels.karpenter\.sh/capacity-type}{" zone="}{.metadata.labels.topology\.kubernetes\.io/zone}{" created="}{.metadata.creationTimestamp}{" ready="}{.status.conditions[?(@.type=="Ready")].lastTransitionTime}{"\n"}{end}' ;;
  capture)
    n="${2:?usage: observe.sh capture NAME}"
    kubectl get events -A --sort-by=.lastTimestamp -o wide > "results/events-${n}.txt" 2>&1
    kubectl get nodeclaims -o wide > "results/nodeclaims-${n}.txt" 2>&1
    # shellcheck disable=SC2086
    kubectl get nodes ${L} -o wide > "results/nodes-${n}.txt" 2>&1
    kubectl -n demo get pods -o wide > "results/pods-${n}.txt" 2>&1
    kubectl -n demo get hpa > "results/hpa-${n}.txt" 2>&1
    echo "captured results/{events,nodeclaims,nodes,pods,hpa}-${n}.txt" ;;
  watch)
    n="${2:?usage: observe.sh watch NAME [SECONDS]}"; d="${3:-900}"
    # shellcheck disable=SC2086
    timeout "${d}" kubectl get nodes -w ${L} --no-headers 2>&1 | ts > "results/watch-nodes-${n}.log" &
    timeout "${d}" kubectl get nodeclaims -w --no-headers 2>&1 | ts > "results/watch-nodeclaims-${n}.log" &
    timeout "${d}" kubectl -n demo get pods -l app=spot-demo -w -o wide --no-headers 2>&1 | ts > "results/watch-pods-${n}.log" &
    timeout "${d}" kubectl -n demo get hpa -w --no-headers 2>&1 | ts > "results/watch-hpa-${n}.log" &
    wait ;;
  window)
    min="${2:-180}"; start=$(date +%s); last=${start}; prev=""
    while :; do
      cur=$(kubectl get nodeclaims -o jsonpath='{range .items[*]}{.metadata.name}/{.metadata.labels.karpenter\.sh/capacity-type}/{.status.conditions[?(@.type=="Ready")].status}{.metadata.deletionTimestamp}{" "}{end}' 2>/dev/null)
      if [ "${cur}" != "${prev}" ]; then last=$(date +%s); prev="${cur}"; echo "$(date -u +%T) nodeclaims: ${cur}"; fi
      g=$(gate); now=$(date +%s)
      if [ "$(tail -1 <<<"${g}")" = STEADY ] && [ $((now - last)) -ge 180 ] && [ $((now - start)) -ge "${min}" ]; then
        echo "$(date -u +%T) WINDOW END: steady, no NodeClaim change for 180 s"; head -1 <<<"${g}"; break
      fi
      if [ $((now - start)) -ge 900 ]; then echo "$(date -u +%T) WINDOW END: 15-min cap (NOT converged)"; head -1 <<<"${g}"; break; fi
      sleep 10
    done ;;
  stopwatch)
    if pkill -f 'kubectl get (nodes|nodeclaims|pods|hpa).* -w'; then echo "watchers stopped"; else echo "no watcher running"; fi ;;
  panes)
    # 4 read-only panes for screen recordings: nodes | probe / Karpenter decisions | NodeClaims + HPA
    command -v tmux >/dev/null || die "tmux is not installed"
    me="$(realpath "$0")"
    tmux kill-session -t spotguard 2>/dev/null || true
    tmux new-session -d -s spotguard -e "AWS_PROFILE=${AWS_PROFILE:-ensah}" -x 220 -y 50 "kubectl get nodes ${L} -w"
    tmux split-window -h -t spotguard "until kubectl -n demo logs -f prober --tail=3; do sleep 3; done"
    tmux split-window -v -t spotguard "${me} karpenter-log"
    tmux select-pane -t spotguard:0.0
    tmux split-window -v -t spotguard "watch -n 2 '${me} nchpa'"
    tmux attach -t spotguard ;;
  karpenter-log)
    until kubectl -n kube-system logs -f deploy/karpenter -c controller --tail=0 \
      | jq -r --unbuffered 'select(.message | test("interrupt|launched|tainted|deleted node|disrupting|initialized")) | "\(.time[11:19]) \(.message) \(.NodeClaim.name // .Node.name // "")"'; do
      sleep 3
    done ;;
  nchpa)
    kubectl get nodeclaims 2>/dev/null; echo
    kubectl -n demo get hpa 2>/dev/null
    echo "pending spot-demo pods: $(kubectl -n demo get pods -l app=spot-demo --field-selector=status.phase=Pending --no-headers 2>/dev/null | wc -l)" ;;
  *) die "unknown command: $1 (state | gate | nctimes | capture NAME | watch NAME [S] | window [MIN_S] | stopwatch | panes | karpenter-log | nchpa)" ;;
esac
