#!/usr/bin/env bash
# Day-1 READ-ONLY account check. Nothing is created: only Describe/List/Get calls, an IAM policy
# simulation and EC2 dry runs. Run it BEFORE `make cluster` (existing project resources count as collisions).
#   aws login --profile ensah-login --remote && make account-check      (works before env.local.sh exists)
# Every result line starts with:
#   PASS / FAIL       requirement met / not met
#   BLOCKED           could not be checked (missing permission, CLI too old, ...)
#   INFO              facts and capacity indicators: a dry run proves PERMISSIONS, never Spot CAPACITY
# Exit code: 1 if anything FAILs, 2 if something is only BLOCKED, 0 otherwise. The full account ID is never printed.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
# Soft guard only (no require_aws): this script must work before env.local.sh exists.
if [ -z "${EXPECTED_ACCOUNT_ID:-}" ] && [ -f ./env.local.sh ]; then
  # shellcheck source=/dev/null
  . ./env.local.sh
fi
export AWS_PROFILE="${AWS_PROFILE:-ensah}"
export AWS_PAGER=""
REGION="us-east-1"                           # project region: the guardrail policy denies every other one
C="${CLUSTER_NAME:-spotguard}"
K8S="${K8S_VERSION:-1.36}"
SYSTEM_TYPE="t3.large"                       # cluster/cluster.yaml (On-Demand system node)
SPOT_TYPES=(c5.large c6i.large c6a.large c7i.large m5.large m6i.large m6a.large m7i.large r5.large r6i.large)
NEED_OD=4                                    # vCPU: system node (2) + "on-demand" NodePool limit (2)
NEED_SPOT=4                                  # vCPU: "spot" NodePool limit (karpenter/nodepools.yaml)

N_PASS=0; N_FAIL=0; N_BLOCKED=0
pass()    { echo "PASS     $*"; N_PASS=$((N_PASS + 1)); }
fail()    { echo "FAIL     $*"; N_FAIL=$((N_FAIL + 1)); }
blocked() { echo "BLOCKED  $*"; N_BLOCKED=$((N_BLOCKED + 1)); }
info()    { echo "INFO     $*"; }
section() { echo; echo "== $*"; }
mask()    { sed -E 's/[0-9]{12}/************/g' <<<"$1" | tr '\n' ' ' | cut -c1-300; }  # one line, IDs hidden

# ------------------------------------------------------------------ 1. identity
section "Identity (profile ${AWS_PROFILE}, region ${REGION})"
command -v aws >/dev/null 2>&1 || { fail "AWS CLI not installed (docs/setup.md)"; exit 1; }
info "$(aws --version 2>&1 | cut -d' ' -f1) (aws login needs >= 2.32)"
if ! read -r ACCOUNT ARN < <(aws sts get-caller-identity --query '[Account,Arn]' --output text 2>/dev/null); then
  fail "no usable credentials for profile ${AWS_PROFILE}: run 'aws login --profile ensah-login --remote' (docs/setup.md)"
  exit 1
fi
MASKED="****${ACCOUNT: -4}"
case "${ARN}" in
  *:root)                fail "root credentials detected: sign in as your IAM user (aws login)"; exit 1 ;;
  arn:aws:iam::*:user/*) pass "IAM user ${ARN##*/} in account ${MASKED}" ;;
  *)                     info "not an IAM user identity (role or federated session) in account ${MASKED}: the IAM simulation is skipped" ;;
esac
# Static keys in ~/.aws/credentials override credential_process: they could point at another account.
if [ -n "$(aws configure get aws_access_key_id --profile "${AWS_PROFILE}" 2>/dev/null)" ]; then
  fail "profile ${AWS_PROFILE} still has static access keys (~/.aws/credentials): remove them and deactivate the keys (docs/troubleshooting.md)"
else
  pass "profile ${AWS_PROFILE} holds no static access keys (temporary credentials only)"
fi
if [ -z "${EXPECTED_ACCOUNT_ID:-}" ]; then
  info "EXPECTED_ACCOUNT_ID not set yet: run 'make env-local' (writes env.local.sh from STS, never prints the ID)"
elif [ "${ACCOUNT}" = "${EXPECTED_ACCOUNT_ID}" ]; then
  pass "account matches EXPECTED_ACCOUNT_ID (env.local.sh)"
else
  fail "account ${MASKED} does not match EXPECTED_ACCOUNT_ID (env.local.sh): wrong profile?"
fi

# ------------------------------------------------------------------ 2. region
section "Region"
if out="$(aws ec2 describe-availability-zones --region "${REGION}" --filters Name=state,Values=available \
            --query 'length(AvailabilityZones)' --output text 2>&1)"; then
  if [ "${out}" -ge 2 ] 2>/dev/null; then pass "${REGION}: ${out} Availability Zones available"
  else fail "${REGION}: only ${out} Availability Zone(s) available"; fi
else
  blocked "describe-availability-zones: $(mask "${out}")"
fi

# ------------------------------------------------------------------ 3. account plan
section "Account plan (Free Tier API)"
if out="$(aws freetier get-account-plan-state --region us-east-1 \
            --query '[accountPlanType,accountPlanStatus,accountPlanRemainingCredits.amount,accountPlanRemainingCredits.unit]' \
            --output text 2>&1)"; then
  read -r plan status credits unit <<<"${out}"
  if [ "${plan}" = "PAID" ]; then
    pass "Paid plan (status ${status})"
  else
    fail "plan ${plan}: the Free plan has no AWS FIS and restricts services. Upgrading is irreversible and YOUR decision (Billing and Cost Management > Free Tier)"
  fi
  if [ -n "${credits}" ] && [ "${credits}" != "None" ]; then
    info "remaining Free Tier credits: ${credits} ${unit} (check 'Applicable products' in Billing > Credits)"
  fi
else
  blocked "freetier get-account-plan-state: $(mask "${out}")"
fi

# ------------------------------------------------------------------ 4. organizations / SCPs
section "AWS Organizations and service control policies"
if out="$(aws organizations describe-organization --query 'Organization.[MasterAccountId,FeatureSet]' --output text 2>&1)"; then
  read -r management features <<<"${out}"
  if [ "${management}" = "${ACCOUNT}" ]; then
    pass "management account of its organization: SCPs do not apply to it"
  else
    info "member of an organization (feature set ${features}): its SCPs apply. Accounts created with the 'new AWS experience' sign-up deny Spot and CreateFleet even on the Paid plan; the dry runs and the simulation below show the effect (docs/troubleshooting.md)"
  fi
elif grep -q "AWSOrganizationsNotInUseException" <<<"${out}"; then
  pass "standalone account: no AWS Organizations, so no service control policy"
else
  blocked "organizations describe-organization: $(mask "${out}")"
fi

# ------------------------------------------------------------------ 5. quotas
section "EC2 vCPU quotas in ${REGION} (the only hard cap on what can run)"
quota_check() {  # quota_check CODE LABEL NEEDED (applied value, else the AWS default)
  local code="$1" label="$2" need="$3" value source="applied"
  if ! value="$(aws service-quotas get-service-quota --region "${REGION}" --service-code ec2 --quota-code "${code}" \
                  --query 'Quota.Value' --output text 2>&1)"; then
    source="AWS default"
    if ! value="$(aws service-quotas get-aws-default-service-quota --region "${REGION}" --service-code ec2 \
                    --quota-code "${code}" --query 'Quota.Value' --output text 2>&1)"; then
      blocked "${label}: $(mask "${value}")"
      return
    fi
  fi
  value="${value%.*}"
  if [ "${value}" -ge "${need}" ] 2>/dev/null; then
    pass "${label}: ${value} vCPU, ${source} (needs >= ${need})"
  else
    fail "${label}: ${value} vCPU, ${source}, needs >= ${need}: the account owner requests an increase as root in Service Quotas (free; the IAM user is denied it on purpose)"
  fi
}
quota_check L-1216C47A "Running On-Demand Standard instances" "${NEED_OD}"
quota_check L-34B43A08 "All Standard Spot Instance Requests" "${NEED_SPOT}"

# ------------------------------------------------------------------ 6-8. launch permissions (dry runs)
section "Launch permissions (EC2 dry runs: nothing is launched)"
DRY_OUT=""
dry_run() {  # dry_run LABEL ec2-subcommand args... ; returns 1 when EC2 gives no permission verdict
  local label="$1"; shift
  DRY_OUT="$(aws ec2 "$@" --region "${REGION}" --dry-run 2>&1)"
  case "${DRY_OUT}" in
    *DryRunOperation*)
      pass "${label}: allowed" ;;
    *UnauthorizedOperation*|*AccessDenied*)
      if grep -qi "service control policy" <<<"${DRY_OUT}"; then
        fail "${label}: denied by a service control policy (new-experience account: see docs/troubleshooting.md)"
      else
        fail "${label}: not authorized: $(mask "${DRY_OUT}")"
      fi ;;
    *PendingVerification*)
      blocked "${label}: AWS is still verifying this account (wait, then run the check again)" ;;
    *)
      return 1 ;;
  esac
}
AMI="$(aws ssm get-parameter --region "${REGION}" \
         --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
         --query Parameter.Value --output text 2>/dev/null)"
if [ -z "${AMI}" ]; then
  blocked "no Amazon Linux 2023 AMI ID from SSM: the RunInstances dry runs are skipped"
else
  for spec in "Spot launch (RunInstances, c6i.large)|c6i.large|spot" "On-Demand launch (RunInstances, ${SYSTEM_TYPE})|${SYSTEM_TYPE}|"; do
    IFS='|' read -r label itype market <<<"${spec}"
    args=(run-instances --image-id "${AMI}" --instance-type "${itype}")
    [ -n "${market}" ] && args+=(--instance-market-options "MarketType=${market}")
    if ! dry_run "${label}" "${args[@]}"; then
      if grep -qiE "VPCIdNotSpecified|default VPC|default subnet" <<<"${DRY_OUT}"; then
        info "${label}: inconclusive, no default VPC in ${REGION} (not a blocker: eksctl creates its own VPC)"
      else
        blocked "${label}: $(mask "${DRY_OUT}")"
      fi
    fi
  done
fi
# Karpenter launches nodes with CreateFleet (type instant). AWS does not document whether a dry run checks the
# launch template before the permissions, so with a placeholder template only DryRunOperation/UnauthorizedOperation
# are verdicts; anything else is reported as INFO and the Organizations check + IAM simulation decide.
# shellcheck disable=SC2016  # $Latest is an EC2 keyword, not a shell variable
if ! dry_run "CreateFleet, Spot (the call Karpenter makes)" create-fleet --type instant \
       --target-capacity-specification 'TotalTargetCapacity=1,DefaultTargetCapacityType=spot' \
       --launch-template-configs '[{"LaunchTemplateSpecification":{"LaunchTemplateName":"spotguard-dry-run-check","Version":"$Latest"},"Overrides":[{"InstanceType":"c6i.large"}]}]'; then
  info "CreateFleet: inconclusive, EC2 answered before the permission check: $(mask "${DRY_OUT}")"
fi

# ------------------------------------------------------------------ 9. IAM simulation
section "IAM simulation of what the project needs (identity policies, plus SCPs if any)"
simulate() {  # simulate RESOURCE_ARN ACTION... : one result line per action
  local resource="$1" out action decision org; shift
  if ! out="$(aws iam simulate-principal-policy --policy-source-arn "${ARN}" --action-names "$@" \
                --resource-arns "${resource}" \
                --context-entries "ContextKeyName=aws:RequestedRegion,ContextKeyValues=${REGION},ContextKeyType=string" \
                --query 'EvaluationResults[].[EvalActionName,EvalDecision,OrganizationsDecisionDetail.AllowedByOrganizations]' \
                --output text 2>&1)"; then
    blocked "IAM simulation of $*: $(mask "${out}")"
    return
  fi
  while read -r action decision org; do
    [ -n "${action}" ] || continue
    [ "${org:-None}" = "None" ] && org=""
    if [ "${decision}" = "allowed" ]; then
      pass "${action} on ${resource##*:}"
    else
      fail "${action} on ${resource##*:}: ${decision}${org:+ (allowed by Organizations: ${org})}"
    fi
  done <<<"${out}"
}
if [[ "${ARN}" == arn:aws:iam::*:user/* ]]; then
  A="arn:aws:iam::${ACCOUNT}"
  # Creation AND teardown: a permission missing at cleanup time would leave billable resources behind.
  simulate "*" ec2:CreateFleet ec2:RunInstances ec2:CreateLaunchTemplate ec2:CreateTags ec2:CreateVpc \
    ec2:TerminateInstances ec2:DeleteLaunchTemplate eks:CreateCluster eks:CreatePodIdentityAssociation \
    eks:DeleteCluster cloudformation:CreateStack cloudformation:DeleteStack ecr:GetAuthorizationToken \
    fis:CreateExperimentTemplate fis:StartExperiment
  simulate "${A}:role/eksctl-${C}-cluster-ServiceRole-SIMULATION" iam:CreateRole iam:PassRole iam:AttachRolePolicy iam:DeleteRole
  simulate "${A}:role/${C}-karpenter" iam:CreateRole iam:PassRole iam:DeleteRole
  simulate "${A}:role/KarpenterNodeRole-${C}" iam:CreateRole iam:AttachRolePolicy iam:DetachRolePolicy iam:DeleteRole
  simulate "${A}:role/${C}-fis-spot" iam:CreateRole iam:PutRolePolicy iam:PassRole iam:DeleteRole
  simulate "${A}:policy/KarpenterControllerNodeLifecyclePolicy-${C}" iam:CreatePolicy iam:ListEntitiesForPolicy iam:DeletePolicy
  simulate "${A}:instance-profile/karpenter/${REGION}/${C}/SIMULATION/${C}_SIMULATION" \
    iam:RemoveRoleFromInstanceProfile iam:DeleteInstanceProfile
  simulate "${A}:oidc-provider/oidc.eks.${REGION}.amazonaws.com/id/SIMULATION" \
    iam:CreateOpenIDConnectProvider iam:DeleteOpenIDConnectProvider
  simulate "arn:aws:sqs:${REGION}:${ACCOUNT}:${C}" sqs:CreateQueue sqs:SendMessage sqs:DeleteQueue
  simulate "arn:aws:events:${REGION}:${ACCOUNT}:rule/Karpenter-${C}-SIMULATION" \
    events:PutRule events:PutTargets events:RemoveTargets events:DeleteRule
  simulate "arn:aws:ecr:${REGION}:${ACCOUNT}:repository/${C}/spot-demo" ecr:CreateRepository ecr:PutImage ecr:DeleteRepository
  simulate "arn:aws:budgets::${ACCOUNT}:budget/${C}-tf-account" budgets:ModifyBudget
else
  info "IAM simulation skipped: it runs only for an IAM user identity (aws login)"
fi

# ------------------------------------------------------------------ 10-11. instance types, AZs, capacity
section "Instance types offered per Availability Zone (a requirement, not capacity)"
TYPES_CSV="$(IFS=,; echo "${SYSTEM_TYPE},${SPOT_TYPES[*]}")"
if out="$(aws ec2 describe-instance-type-offerings --region "${REGION}" --location-type availability-zone \
            --filters "Name=instance-type,Values=${TYPES_CSV}" \
            --query 'InstanceTypeOfferings[].[InstanceType,Location]' --output text 2>&1)"; then
  zones_of() { awk -v t="$1" '$1 == t' <<<"${out}" | wc -l; }
  n="$(zones_of "${SYSTEM_TYPE}")"
  if [ "${n}" -ge 2 ]; then pass "${SYSTEM_TYPE} (system node) offered in ${n} AZs"
  else fail "${SYSTEM_TYPE} (system node) offered in only ${n} AZ(s)"; fi
  wide=0
  for t in "${SPOT_TYPES[@]}"; do [ "$(zones_of "${t}")" -ge 2 ] && wide=$((wide + 1)); done
  if [ "${wide}" -ge 5 ]; then pass "Spot diversification: ${wide}/${#SPOT_TYPES[@]} candidate .large types offered in >= 2 AZs"
  else fail "Spot diversification: only ${wide}/${#SPOT_TYPES[@]} candidate types offered in >= 2 AZs"; fi
else
  blocked "describe-instance-type-offerings: $(mask "${out}")"
fi
section "Spot capacity indicator (INFO only: no check can guarantee Spot capacity)"
if out="$(aws ec2 get-spot-placement-scores --region "${REGION}" --region-names "${REGION}" \
            --single-availability-zone --target-capacity 2 --instance-types "${SPOT_TYPES[@]}" \
            --query 'SpotPlacementScores[].[AvailabilityZoneId,Score]' --output text 2>&1)"; then
  info "placement score per zone (1-10, higher = more likely) for 2 instances: $(sort -k2,2nr <<<"${out}" | awk '{printf "%s=%s ", $1, $2}')"
else
  info "Spot placement score unavailable: $(mask "${out}")"
fi

# ------------------------------------------------------------------ 12-13. EKS and FIS
section "Amazon EKS ${K8S} and AWS FIS"
if out="$(aws eks describe-cluster-versions --region "${REGION}" --cluster-versions "${K8S}" \
            --query 'clusterVersions[0].[versionStatus,endOfStandardSupportDate]' --output text 2>&1)"; then
  read -r vstatus eos <<<"${out}"
  case "${vstatus}" in
    STANDARD_SUPPORT) pass "Kubernetes ${K8S}: standard support (\$0.10/h per cluster) until ${eos%%T*}" ;;
    EXTENDED_SUPPORT) fail "Kubernetes ${K8S}: EXTENDED support costs \$0.60/h: use a newer version supported by Karpenter" ;;
    *)                fail "Kubernetes ${K8S}: status '${vstatus}'" ;;
  esac
else
  blocked "eks describe-cluster-versions: $(mask "${out}")"
fi
for addon in eks-pod-identity-agent metrics-server; do
  if ! out="$(aws eks describe-addon-versions --region "${REGION}" --kubernetes-version "${K8S}" --addon-name "${addon}" \
                --query 'length(addons)' --output text 2>&1)"; then
    blocked "EKS add-on ${addon}: $(mask "${out}")"
  elif [ "${out}" -ge 1 ] 2>/dev/null; then
    pass "EKS add-on ${addon} available for ${K8S}"
  else
    fail "EKS add-on ${addon} not available for ${K8S}"
  fi
done
if out="$(aws fis get-action --region "${REGION}" --id aws:ec2:send-spot-instance-interruptions \
            --query 'action.id' --output text 2>&1)"; then
  pass "FIS action ${out} available (experiment reports stay disabled: they cost \$5 each)"
else
  fail "FIS action aws:ec2:send-spot-instance-interruptions unavailable: $(mask "${out}")"
fi

# ------------------------------------------------------------------ 14. collisions and capacity
section "Name collisions (before 'make cluster', nothing of the cluster may exist)"
collision() {  # collision LABEL command... : PASS when the command prints nothing
  local label="$1" out; shift
  if ! out="$("$@" 2>/dev/null)"; then blocked "${label}: AWS call failed (permission or CLI error)"; return; fi
  out="$(tr '\t' ' ' <<<"${out}" | grep -vE '^\s*(None)?\s*$')"
  if [ -z "${out}" ]; then pass "${label}: none"
  else fail "${label} already exists: $(mask "${out}") (make leftovers, then make cleanup)"; fi
}
collision "EKS cluster ${C}"        aws eks list-clusters --region "${REGION}" --query "clusters[?@=='${C}']" --output text
collision "CloudFormation stacks"   aws cloudformation list-stacks --region "${REGION}" --query "StackSummaries[?StackStatus!='DELETE_COMPLETE' && (starts_with(StackName,'eksctl-${C}-') || StackName=='Karpenter-${C}')].[StackName,StackStatus]" --output text
collision "Karpenter IAM roles"     aws iam list-roles --query "Roles[?RoleName=='KarpenterNodeRole-${C}' || RoleName=='${C}-karpenter'].RoleName" --output text
collision "Karpenter IAM policies"  aws iam list-policies --scope Local --query "Policies[?ends_with(PolicyName,'-${C}')].PolicyName" --output text
collision "SQS queue ${C}"          aws sqs list-queues --region "${REGION}" --queue-name-prefix "${C}" --query QueueUrls --output text
if out="$(aws ecr describe-repositories --region "${REGION}" --query "repositories[?repositoryName=='${C}/spot-demo'].repositoryName" --output text 2>/dev/null)"; then
  info "ECR repository ${C}/spot-demo: $([ -n "${out}" ] && echo "present (created by make tf-apply)" || echo "not created yet (make tf-apply)")"
else
  blocked "ECR repository lookup: AWS call failed (permission or CLI error)"
fi
section "Capacity and access"
if out="$(aws ec2 describe-vpcs --region "${REGION}" --query 'length(Vpcs)' --output text 2>&1)"; then
  if [ "${out}" -lt 5 ] 2>/dev/null; then pass "VPCs in ${REGION}: ${out} (eksctl needs 1 free slot of the default 5)"
  else fail "VPCs in ${REGION}: ${out}: no free slot for the eksctl VPC"; fi
else
  blocked "describe-vpcs: $(mask "${out}")"
fi
if aws iam get-role --role-name AWSServiceRoleForEC2Spot >/dev/null 2>&1; then
  info "Spot service-linked role: present"
else
  info "Spot service-linked role: absent (scripts/30-install-karpenter.sh creates it)"
fi

# ------------------------------------------------------------------ 15. budgets
section "Budgets (an alert, never a spending limit)"
if out="$(aws budgets describe-budgets --account-id "${ACCOUNT}" \
            --query 'Budgets[].[BudgetName,BudgetLimit.Amount,BudgetLimit.Unit,TimeUnit,CostTypes.IncludeCredit,to_string(FilterExpression)]' \
            --output text 2>&1)"; then
  if [ -z "${out}" ] || [ "${out}" = "None" ]; then
    fail "no budget: create one in the console, or set enable_account_budget = true in terraform.tfvars"
  else
    excluded=0
    while IFS=$'\t' read -r name amount unit period credit filter; do
      [ -n "${name}" ] || continue
      # Newer budgets (Metrics + FilterExpression) have no CostTypes: credits are excluded only by a
      # "Charge type" (RECORD_TYPE) filter, otherwise the cost is measured net of credits.
      if [ "${credit}" = "None" ]; then
        case "${filter}" in
          *RECORD_TYPE*Credit*|*Credit*RECORD_TYPE*) [[ "${filter}" == *'"Not"'* ]] && credit="False" || credit="True" ;;
          *RECORD_TYPE*) credit="False" ;;  # explicit list of record types, without Credit
          *) credit="True" ;;
        esac
      fi
      case "${credit}" in
        False) excluded=$((excluded + 1))
               info "budget '${name}': ${amount} ${unit} ${period,,}, credits excluded: alerts on real usage" ;;
        True)  info "budget '${name}': ${amount} ${unit} ${period,,}, credits INCLUDED: measures what is left to pay after credits (an out-of-pocket alarm, silent while credits cover usage)" ;;
        *)     info "budget '${name}': ${amount} ${unit} ${period,,}, credit setting unknown (check it in the console)" ;;
      esac
      [[ "${name}" == "${C}-tf-"* ]] && info "budget '${name}' comes from Terraform: keep it only if no console budget does the same job"
    done <<<"${out}"
    if [ "${excluded}" -ge 1 ]; then pass "${excluded} budget(s) measure the cost with credits excluded"
    else fail "no budget excludes credits: edit one (Budgets > Edit > Filters > Charge type: exclude Credit; older budgets: Advanced options > untick Credits)"; fi
  fi
else
  blocked "budgets describe-budgets: $(mask "${out}") (root: activate 'IAM user and role access to Billing information')"
fi

echo
echo "RESULT: ${N_PASS} PASS, ${N_FAIL} FAIL, ${N_BLOCKED} BLOCKED (account ${MASKED}, region ${REGION})"
[ "${N_FAIL}" -eq 0 ] || exit 1
[ "${N_BLOCKED}" -eq 0 ] || exit 2
exit 0
