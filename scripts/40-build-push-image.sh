#!/usr/bin/env bash
# Phase 5a — Construction de l'image Docker (linux/amd64) et envoi vers Amazon ECR.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${IMAGE_TAG:?lancez avant : source ./env.sh}"

ECR_REPO="$(terraform -chdir=terraform output -raw ecr_repository_url)"
aws ecr get-login-password --region "${AWS_DEFAULT_REGION}" \
  | docker login --username AWS --password-stdin "${ECR_REPO%%/*}"

# --platform : indispensable sur Mac Apple Silicon (les nœuds du cluster sont en amd64)
docker build --platform linux/amd64 -t "${ECR_REPO}:${IMAGE_TAG}" app/
docker push "${ECR_REPO}:${IMAGE_TAG}"
echo "Image publiée : ${ECR_REPO}:${IMAGE_TAG}"
