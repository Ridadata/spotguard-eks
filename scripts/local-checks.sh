#!/usr/bin/env bash
# All local quality checks — NO AWS access, nothing billed. Same entry point for humans, `make check` and CI.
# Optional tools that are missing are skipped locally but are REQUIRED in CI (CI=true).
# Usage: ./scripts/local-checks.sh
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

FAILED=0
STRICT="${CI:-false}"
pass() { echo "  PASS  $*"; }
fail() { echo "  FAIL  $*"; FAILED=$((FAILED + 1)); }
skip() {
  if [ "${STRICT}" = "true" ]; then fail "$* (tool required in CI)"; else echo "  SKIP  $*"; fi
}
have() { command -v "$1" >/dev/null 2>&1; }

# A real Python >= 3.10 (on Windows, "python3" can be the Microsoft Store stub)
PY=""
for candidate in python3 python; do
  if have "${candidate}" && "${candidate}" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
    PY="${candidate}"
    break
  fi
done

SHELL_FILES=(env.sh env.local.sh.example scripts/*.sh scripts/lib/*.sh .githooks/pre-push)

echo "== Shell"
syntax_ok=1
for f in "${SHELL_FILES[@]}"; do
  bash -n "${f}" || { fail "bash -n ${f}"; syntax_ok=0; }
done
[ "${syntax_ok}" -eq 1 ] && pass "bash -n (${#SHELL_FILES[@]} files)"
if have shellcheck; then
  if shellcheck -x "${SHELL_FILES[@]}"; then pass "shellcheck"; else fail "shellcheck"; fi
else
  skip "shellcheck not installed"
fi

echo "== Python"
if [ -n "${PY}" ]; then
  if "${PY}" -B - app/app.py scripts/cost_analysis.py scripts/analyze_session.py scripts/export_prometheus.py monitoring/gen_dashboard.py tests/*.py <<'EOF'; then
import sys
for path in sys.argv[1:]:
    compile(open(path, encoding="utf-8").read(), path, "exec")
EOF
    pass "syntax (compile)"
  else
    fail "Python syntax"
  fi
  if "${PY}" -B -m unittest discover -s tests >/dev/null 2>&1; then
    pass "unit tests"
  else
    "${PY}" -B -m unittest discover -s tests
    fail "unit tests"
  fi
else
  fail "no Python >= 3.10 found"
fi

echo "== YAML"
if [ -n "${PY}" ] && "${PY}" -c 'import yaml' >/dev/null 2>&1; then
  if "${PY}" -B - k8s/*.yaml karpenter/*.yaml cluster/*.yaml monitoring/*.yaml .github/workflows/*.yaml .pre-commit-config.yaml <<'EOF'; then
import sys, yaml
for path in sys.argv[1:]:
    list(yaml.safe_load_all(open(path, encoding="utf-8")))
EOF
    pass "YAML syntax (PyYAML)"
  else
    fail "YAML syntax"
  fi
elif have yamllint; then
  if yamllint -d relaxed k8s karpenter cluster monitoring .github; then pass "yamllint (relaxed)"; else fail "yamllint"; fi
else
  skip "YAML syntax (neither PyYAML nor yamllint installed)"
fi

echo "== Kubernetes manifests (kubeconform)"
if have kubeconform; then
  TMP="$(mktemp -d)"
  # Render the envsubst templates with dummy values, exactly as the deployment scripts do.
  # shellcheck disable=SC2016  # literal list of the variables envsubst may replace
  ECR_REPO="123456789012.dkr.ecr.us-east-1.amazonaws.com/ci/spot-demo" IMAGE_TAG="ci" \
    envsubst '${ECR_REPO} ${IMAGE_TAG}' < k8s/20-deployment.yaml > "${TMP}/20-deployment.yaml"
  # shellcheck disable=SC2016
  CLUSTER_NAME="ci-cluster" ALIAS_VERSION="v20261120" \
    envsubst '${CLUSTER_NAME} ${ALIAS_VERSION}' < karpenter/nodepools.yaml > "${TMP}/nodepools.yaml"
  if kubeconform -strict -summary -ignore-missing-schemas \
       -schema-location default \
       -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json' \
       "${TMP}/20-deployment.yaml" "${TMP}/nodepools.yaml" \
       k8s/00-namespace.yaml k8s/10-rbac.yaml k8s/30-service.yaml k8s/40-pdb.yaml k8s/50-podmonitor.yaml \
       k8s/60-prober.yaml k8s/70-hpa.yaml k8s/80-inflate.yaml k8s/90-load.yaml; then
    pass "kubeconform"
  else
    fail "kubeconform"
  fi
  rm -rf "${TMP}"
else
  skip "kubeconform not installed"
fi

echo "== Terraform"
if have terraform; then
  if terraform -chdir=terraform fmt -check -recursive >/dev/null; then pass "terraform fmt"; else fail "terraform fmt (run: terraform -chdir=terraform fmt -recursive)"; fi
else
  skip "terraform not installed"
fi

echo "== Secrets"
if have gitleaks; then
  if gitleaks dir --no-banner --redact . >/dev/null 2>&1; then pass "gitleaks"; else fail "gitleaks found something (run: gitleaks dir -v .)"; fi
else
  # Fallback: obvious credential patterns in tracked files
  if git grep -nIE '(AKIA|ASIA)[A-Z0-9]{16}|aws_secret_access_key *=|BEGIN [A-Z ]*PRIVATE KEY|ghp_[A-Za-z0-9]{20,}|github_pat_' -- . ':!scripts/local-checks.sh' >/dev/null 2>&1; then
    fail "possible secret in tracked files (git grep)"
  else
    pass "no obvious secret (git grep fallback; install gitleaks for a full scan)"
  fi
fi

echo
if [ "${FAILED}" -eq 0 ]; then
  echo "All local checks passed."
  exit 0
fi
echo "${FAILED} check(s) failed."
exit 1
