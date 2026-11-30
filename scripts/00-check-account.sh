#!/usr/bin/env bash
# Vérifie le compte AWS AVANT de commencer : identité, quotas vCPU, droit de lancer des instances Spot.
set -uo pipefail
REGION="${AWS_DEFAULT_REGION:-us-east-1}"

echo "== Identité AWS utilisée"
aws sts get-caller-identity --output table || { echo "AWS CLI non configurée (aws configure)"; exit 1; }

echo "== Quotas EC2 (vCPU) dans ${REGION}"
for code in L-1216C47A L-34B43A08; do   # On-Demand standard | Spot standard
  aws service-quotas get-service-quota --region "${REGION}" --service-code ec2 --quota-code "${code}" \
    --query 'Quota.[QuotaName,Value]' --output text
done

echo "== Test à blanc (dry-run) : le compte peut-il lancer une instance Spot ?"
AMI=$(aws ssm get-parameter --region "${REGION}" \
  --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
  --query Parameter.Value --output text)
OUT=$(aws ec2 run-instances --region "${REGION}" --dry-run --image-id "${AMI}" \
  --instance-type t3.micro --instance-market-options 'MarketType=spot' 2>&1)
if grep -q "DryRunOperation" <<<"${OUT}"; then
  echo "OK : les instances Spot sont autorisées sur ce compte."
else
  echo "ATTENTION : lancement Spot refusé :"
  echo "${OUT}"
  echo "-> Si le message mentionne une 'explicit deny' / 'service control policy' : passez le compte"
  echo "   au Paid plan (Console > Billing > Upgrade plan). Les crédits restants restent utilisables."
fi
