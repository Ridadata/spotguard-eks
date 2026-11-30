# env.sh — variables communes du projet.
# Usage (dans CHAQUE nouveau terminal, depuis la racine du dépôt) :  source ./env.sh

export AWS_DEFAULT_REGION="us-east-1"   # région la moins chère et avec le plus de capacité Spot
export AWS_PARTITION="aws"
export CLUSTER_NAME="spot-k8s-ensah"    # court : sert à nommer rôles IAM, file SQS, piles CloudFormation
export K8S_VERSION="1.36"               # version EKS (standard support) compatible Karpenter >= 1.13
export KARPENTER_NAMESPACE="kube-system"
export KARPENTER_VERSION="1.15.3"       # vérifier la dernière version sur https://karpenter.sh
export ENABLE_ZONAL_SHIFT="true"
export IMAGE_TAG="1.0.0"

export AWS_ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
export TEMPOUT="$(mktemp)"
# Version figée de l'AMI EKS AL2023 : évite que Karpenter remplace les nœuds ("drift")
# à chaque nouvelle AMI publiée pendant le projet.
export ALIAS_VERSION="$(aws ssm get-parameter --name "/aws/service/eks/optimized-ami/${K8S_VERSION}/amazon-linux-2023/x86_64/standard/recommended/image_id" --query Parameter.Value | xargs aws ec2 describe-images --query 'Images[0].Name' --image-ids | sed -E 's/^.*(v[[:digit:]]+).*$/\1/')"

echo "Compte=${AWS_ACCOUNT_ID}  Région=${AWS_DEFAULT_REGION}  Cluster=${CLUSTER_NAME}"
echo "K8s=${K8S_VERSION}  Karpenter=${KARPENTER_VERSION}  AMI=al2023@${ALIAS_VERSION}"
