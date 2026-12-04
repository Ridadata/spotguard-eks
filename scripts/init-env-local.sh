#!/usr/bin/env bash
# Writes env.local.sh (ignored by Git) with EXPECTED_ACCOUNT_ID read from STS. One read-only AWS call;
# the full account ID is never printed. Run it once, after `aws login`, from any directory:
#   make env-local                          (refuses to overwrite an existing env.local.sh)
#   ./scripts/init-env-local.sh --force     (rewrites it, e.g. after switching accounts on purpose)
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
export AWS_PROFILE="${AWS_PROFILE:-ensah}"

if [ -f env.local.sh ] && [ "${1:-}" != "--force" ]; then
  die "env.local.sh already exists (use --force to rewrite it)"
fi
# Static keys in ~/.aws/credentials would override credential_process and could point at another account.
if [ -n "$(aws configure get aws_access_key_id --profile "${AWS_PROFILE}" 2>/dev/null)" ]; then
  die "profile ${AWS_PROFILE} still has static access keys in ~/.aws/credentials: remove them first (docs/troubleshooting.md)"
fi
read -r account arn < <(aws sts get-caller-identity --query '[Account,Arn]' --output text 2>/dev/null) \
  || die "no usable AWS identity for profile ${AWS_PROFILE}: run 'aws login --profile ensah-login --remote' (docs/setup.md)"
case "${arn}" in
  *:root) die "root credentials are not allowed: sign in as your IAM user" ;;
esac
[[ "${account}" =~ ^[0-9]{12}$ ]] || die "unexpected account ID format returned by STS"

umask 077
while IFS= read -r line; do
  if [[ "${line}" == "export EXPECTED_ACCOUNT_ID="* ]]; then
    printf 'export EXPECTED_ACCOUNT_ID="%s"   # written by scripts/init-env-local.sh from STS\n' "${account}"
  else
    printf '%s\n' "${line}"
  fi
done < env.local.sh.example > env.local.sh
# A non-default profile (e.g. the partner's own IAM user) is kept for the next `source ./env.sh`
if [ "${AWS_PROFILE}" != "ensah" ]; then
  printf 'export AWS_PROFILE="%s"\n' "${AWS_PROFILE}" >> env.local.sh
fi
chmod 600 env.local.sh   # umask does not change an existing file rewritten with --force
echo "env.local.sh written: account ****${account: -4}, identity ${arn##*/}, profile ${AWS_PROFILE}"
