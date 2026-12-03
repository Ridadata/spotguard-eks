#!/usr/bin/env bash
# Phase 9 — Delete the cluster and EVERYTHING that costs money, then run a BLOCKING final check.
#   ./scripts/99-cleanup.sh         -> end of session (keeps ECR + budget + FIS template, which are free/cents)
#   ./scripts/99-cleanup.sh --all   -> end of project (also deletes the Terraform resources)
# Best effort: keeps going on errors, then exits 1 if anything is left (see scripts/check-leftovers.sh).
# ASSUME_YES=1 skips the confirmation.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
require_aws
C="${CLUSTER_NAME}"
MODE="${1:-}"
confirm "Delete cluster ${C} and all its resources${MODE:+ (${MODE}: Terraform resources too)}?"

karpenter_instance_ids() {   # instances launched by Karpenter for THIS cluster only (never anything else in the account)
  aws ec2 describe-instances \
    --filters "Name=tag-key,Values=karpenter.sh/nodepool" "Name=tag:kubernetes.io/cluster/${C},Values=owned" \
              "Name=instance-state-name,Values=pending,running,stopping,stopped" \
    --query 'Reservations[].Instances[].InstanceId' --output text
}
terminate_leftover_instances() {
  local ids
  ids="$(karpenter_instance_ids)"
  [ -z "${ids}" ] && return 0
  echo "   terminating directly: ${ids}"
  # shellcheck disable=SC2086  # word splitting wanted: one argument per instance ID
  aws ec2 terminate-instances --instance-ids ${ids} >/dev/null \
    && aws ec2 wait instance-terminated --instance-ids ${ids}
}

if [[ "$(kubectl config current-context 2>/dev/null)" == *"${C}"* ]] && kubectl get --raw=/readyz >/dev/null 2>&1; then
  echo "1) Application, PDB and any LoadBalancer Service"
  kubectl delete namespace demo --ignore-not-found --timeout=5m
  kubectl get svc -A -o jsonpath='{range .items[?(@.spec.type=="LoadBalancer")]}{.metadata.namespace}{" "}{.metadata.name}{"\n"}{end}' \
    | while read -r ns name; do [ -n "${name}" ] && kubectl -n "${ns}" delete svc "${name}" --timeout=5m; done
  echo "2) NodePools: Karpenter drains then terminates its nodes"
  kubectl delete nodepools --all --ignore-not-found --timeout=2m
  kubectl wait --for=delete nodeclaims --all --timeout=10m 2>/dev/null || true
  echo "3) EC2NodeClass: Karpenter deletes its instance profile"
  kubectl delete ec2nodeclasses --all --ignore-not-found --timeout=5m || true
  echo "4) Uninstall Karpenter and the monitoring stack"
  helm uninstall karpenter -n "${KARPENTER_NAMESPACE:-kube-system}" --wait --timeout 5m 2>/dev/null || true
  helm uninstall kps -n monitoring --wait --timeout 5m 2>/dev/null || true
else
  echo "Cluster not reachable with kubectl: cleaning up through the AWS APIs only"
fi

echo "5) Safety net: Karpenter instances still running (by cluster tags)"
terminate_leftover_instances || echo "!! termination failed (see above)"

echo "6) Instance profiles left on KarpenterNodeRole-${C}"
for ip in $(aws iam list-instance-profiles-for-role --role-name "KarpenterNodeRole-${C}" \
              --query 'InstanceProfiles[].InstanceProfileName' --output text 2>/dev/null); do
  aws iam remove-role-from-instance-profile --instance-profile-name "${ip}" --role-name "KarpenterNodeRole-${C}" \
    && aws iam delete-instance-profile --instance-profile-name "${ip}" && echo "   deleted: ${ip}"
done

echo "7) Launch templates created by Karpenter"
for lt in $(aws ec2 describe-launch-templates --filters "Name=tag:karpenter.k8s.aws/cluster,Values=${C}" \
              --query 'LaunchTemplates[].LaunchTemplateName' --output text); do
  aws ec2 delete-launch-template --launch-template-name "${lt}" >/dev/null && echo "   deleted: ${lt}"
done

echo "8) EKS cluster, system node group and VPC (~10-15 min) — BEFORE the Karpenter stack (IAM dependencies)"
if aws eks describe-cluster --name "${C}" >/dev/null 2>&1 \
   || aws cloudformation describe-stacks --stack-name "eksctl-${C}-cluster" >/dev/null 2>&1; then
  if ! eksctl delete cluster --name "${C}" --region "${AWS_DEFAULT_REGION}" --wait --disable-nodegroup-eviction; then
    echo "   retrying after terminating leftover instances"
    terminate_leftover_instances
    eksctl delete cluster --name "${C}" --region "${AWS_DEFAULT_REGION}" --wait --disable-nodegroup-eviction
  fi
fi

echo "9) Karpenter CloudFormation stack (node role, policies, SQS queue, EventBridge rules)"
if aws cloudformation describe-stacks --stack-name "Karpenter-${C}" >/dev/null 2>&1; then
  aws cloudformation delete-stack --stack-name "Karpenter-${C}"
  aws cloudformation wait stack-delete-complete --stack-name "Karpenter-${C}" \
    || echo "!! stack Karpenter-${C} failed to delete (see the CloudFormation console)"
fi

if [ "${MODE}" = "--all" ]; then
  echo "10) Terraform resources (ECR, budget, FIS)"
  if [ -f terraform/terraform.tfstate ]; then
    terraform -chdir=terraform destroy -auto-approve
  else
    echo "!! no local Terraform state: deleting with the AWS CLI"
    aws ecr delete-repository --repository-name "${C}/spot-demo" --force >/dev/null 2>&1 || true
    aws budgets delete-budget --account-id "${AWS_ACCOUNT_ID}" --budget-name "${C}-tf-account" 2>/dev/null || true
    aws budgets delete-budget --account-id "${AWS_ACCOUNT_ID}" --budget-name "${C}-tf-project" 2>/dev/null || true
    for t in $(aws fis list-experiment-templates \
                 --query "experimentTemplates[?tags.Name=='${C}-spot-interruption'].id" --output text); do
      aws fis delete-experiment-template --id "${t}" >/dev/null && echo "   deleted FIS template: ${t}"
    done
    aws iam delete-role-policy --role-name "${C}-fis-spot" --policy-name "${C}-fis-spot-interruptions" 2>/dev/null || true
    aws iam delete-role --role-name "${C}-fis-spot" 2>/dev/null || true
  fi
fi

echo "11) Final check (read-only)"
exec ./scripts/check-leftovers.sh "${MODE}"
