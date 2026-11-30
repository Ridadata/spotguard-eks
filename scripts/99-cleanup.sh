#!/usr/bin/env bash
# Phase 9 — Suppression du cluster et de tout ce qui coûte.
#   ./scripts/99-cleanup.sh         -> supprime le cluster (garde ECR + budget pour la séance suivante)
#   ./scripts/99-cleanup.sh --all   -> supprime AUSSI les ressources Terraform (fin de projet)
set -uo pipefail
cd "$(dirname "$0")/.."
: "${CLUSTER_NAME:?lancez avant : source ./env.sh}"

echo "1) Application (et un éventuel Service LoadBalancer)"
kubectl delete namespace demo --ignore-not-found --wait=true

echo "2) NodePools : Karpenter draine puis termine ses nœuds"
kubectl delete nodepools --all --ignore-not-found
kubectl wait --for=delete nodeclaims --all --timeout=10m 2>/dev/null || true
kubectl delete ec2nodeclasses --all --ignore-not-found   # Karpenter supprime aussi son instance profile
kubectl wait --for=delete ec2nodeclasses --all --timeout=5m 2>/dev/null || true

echo "3) Désinstallation de Karpenter et de la supervision"
helm uninstall karpenter -n "${KARPENTER_NAMESPACE}" || true
helm uninstall kps -n monitoring || true

echo "4) Pile CloudFormation Karpenter (rôles IAM, file SQS, règles EventBridge)"
aws cloudformation delete-stack --stack-name "Karpenter-${CLUSTER_NAME}"
aws cloudformation wait stack-delete-complete --stack-name "Karpenter-${CLUSTER_NAME}" \
  || echo "!! Échec : vérifiez la pile Karpenter-${CLUSTER_NAME} dans la console CloudFormation"

echo "5) Launch templates créés par Karpenter"
for lt in $(aws ec2 describe-launch-templates \
              --filters "Name=tag:karpenter.k8s.aws/cluster,Values=${CLUSTER_NAME}" \
              --query 'LaunchTemplates[].LaunchTemplateName' --output text); do
  aws ec2 delete-launch-template --launch-template-name "${lt}" >/dev/null && echo "   supprimé : ${lt}"
done

echo "6) Cluster EKS, groupe de nœuds système et VPC (~10 min)"
eksctl delete cluster --name "${CLUSTER_NAME}" --region "${AWS_DEFAULT_REGION}" --wait

if [ "${1:-}" = "--all" ]; then
  echo "7) Ressources Terraform (ECR, budget, FIS)"
  terraform -chdir=terraform destroy -auto-approve
fi

echo "8) Contrôle final — les tableaux suivants doivent être VIDES"
aws ec2 describe-instances \
  --filters "Name=tag-key,Values=kubernetes.io/cluster/${CLUSTER_NAME}" \
            "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[].Instances[].[InstanceId,InstanceType,State.Name]' --output table
aws ec2 describe-volumes --filters Name=status,Values=available \
  --query 'Volumes[].[VolumeId,Size,CreateTime]' --output table
aws elbv2 describe-load-balancers --query 'LoadBalancers[].LoadBalancerName' --output table
aws elb describe-load-balancers --query 'LoadBalancerDescriptions[].LoadBalancerName' --output table
aws eks list-clusters --query 'clusters' --output table
