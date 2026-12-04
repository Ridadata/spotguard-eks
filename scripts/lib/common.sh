# shellcheck shell=bash
# scripts/lib/common.sh — shared guards, sourced at the top of the scripts (do not execute it).

die() {
  echo "ERROR: $*" >&2
  exit 1
}

# Right profile, right account, never root.
require_aws() {
  : "${CLUSTER_NAME:?run 'source ./env.sh' first}"
  [ -n "${AWS_PROFILE:-}" ] || die "AWS_PROFILE is empty: run 'source ./env.sh'"
  local account arn
  read -r account arn < <(aws sts get-caller-identity --query '[Account,Arn]' --output text 2>/dev/null) \
    || die "no usable AWS identity for profile ${AWS_PROFILE} (session expired? run: aws login --profile ensah-login --remote)"
  case "${arn}" in
    *:root) die "root credentials are not allowed" ;;
  esac
  [ "${account}" = "${EXPECTED_ACCOUNT_ID:-}" ] \
    || die "AWS account ****${account: -4} does not match EXPECTED_ACCOUNT_ID (run 'make env-local' once, or check AWS_PROFILE)"
}

# kubectl must target OUR EKS cluster (never docker-desktop or any other cluster).
require_kube() {
  local ctx
  ctx="$(kubectl config current-context 2>/dev/null)" \
    || die "no kubectl context: aws eks update-kubeconfig --name ${CLUSTER_NAME}"
  case "${ctx}" in
    *"${CLUSTER_NAME}"*) ;;
    *) die "kubectl context '${ctx}' is not cluster ${CLUSTER_NAME}" ;;
  esac
}

# Ask before an action that costs money or destroys something. ASSUME_YES=1 skips the question.
confirm() {
  [ "${ASSUME_YES:-0}" = "1" ] && return 0
  local answer
  read -r -p "$* [yes/N] " answer
  [ "${answer}" = "yes" ] || die "aborted"
}

# First Karpenter Spot node (or empty). awk reads all input, so no SIGPIPE under pipefail.
first_spot_node() {
  kubectl get nodes -l karpenter.sh/capacity-type=spot -o jsonpath='{.items[*].metadata.name}' | awk '{print $1}'
}
