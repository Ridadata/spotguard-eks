#!/usr/bin/env bash
# Phase 5a — Build the Docker image (linux/amd64) and push it to Amazon ECR.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
require_aws
: "${IMAGE_TAG:?run 'source ./env.sh' first}"

docker info >/dev/null 2>&1 || die "Docker daemon not reachable (start Docker Desktop and enable its WSL integration)"
# Looked up by name, so it works without the local Terraform state (either team member can run it)
ECR_REPO="$(aws ecr describe-repositories --repository-names "${CLUSTER_NAME}/spot-demo" \
  --query 'repositories[0].repositoryUri' --output text)" || die "ECR repository not found: run 'make tf-apply' first"

aws ecr get-login-password --region "${AWS_DEFAULT_REGION}" \
  | docker login --username AWS --password-stdin "${ECR_REPO%%/*}"

# --platform: required on Apple Silicon Macs (the cluster nodes are amd64)
docker build --platform linux/amd64 -t "${ECR_REPO}:${IMAGE_TAG}" app/
docker push "${ECR_REPO}:${IMAGE_TAG}"
echo "Image pushed: ${ECR_REPO##*/}:${IMAGE_TAG}"
