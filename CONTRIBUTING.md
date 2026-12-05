# Contributing

Two-person team: **Rida ADERKANE** (`Ridadata`) and **Mohamed Amine EL ABIDI** (`mohamedamineelabidi`).

## Workflow

1. Update `main`, then branch: `feat/<topic>`, `fix/<topic>`, `docs/<topic>` (also `ci/…`, `chore/…`).
2. Commit with **Conventional Commits**: `type(scope): summary`, for example
   `fix(scripts): make cleanup fail on leftovers`.
   - Types: `feat`, `fix`, `docs`, `ci`, `chore`, `refactor`, `test`.
   - Scopes: `app`, `k8s`, `karpenter`, `cluster`, `terraform`, `monitoring`, `scripts`, `ci`, `docs`, `ai`.
3. Run `make check` before pushing. It needs no AWS account.
4. Open a **small** pull request (≲ 300 changed lines) and fill in the template. The **other member reviews**;
   while one member works alone (Rida, since 2026-12-05), the review is optional.
5. Merge with **squash** once CI is green (and the review is approved, when there is one). The PR title becomes the commit message,
   and the branch is deleted on merge.

## Protecting `main`

The repository is private on GitHub Free, which **cannot enforce branch protection** on private repositories.
Until the owner's account has GitHub Pro (free with the GitHub Student Developer Pack):

- follow the rule "**PR + review + green CI, never a direct push to `main`**";
- install the local guard once per clone:

  ```bash
  cp .githooks/pre-push .git/hooks/pre-push && chmod +x .git/hooks/pre-push
  ```

  Do not set `core.hooksPath` for this repository; it would bypass a global hooks setup.

Once Pro is active, protect `main` (PR + 1 approval + required check `verifier` + linear history + no force push).

## Rules that matter for this project

- **Personal AWS account with credits** (Rida's): every billable or destructive command is approved before it
  runs, and every session ends with `make cleanup` showing "nothing left ✅". Sign in with `aws login`; never
  create access keys ([docs/setup.md](docs/setup.md)).
- **IAM:** a new AWS action or resource name must be added to `iam/spotguard-operator-policy.json`, or the
  operator user gets `AccessDenied` in the middle of a session.
- **No secrets in Git:** no keys, `env.local.sh`, `terraform.tfvars`, tfstate/tfplan, kubeconfig, or
  `results/` logs. CI runs gitleaks.
- **Tags:** every new billable AWS resource carries `project=spotguard`, and the cleanup and leftover
  check cover it.
- **Consistency:** names (cluster, NodePools, labels, ports) are used across scripts, manifests and docs.
  Update the docs in the same PR as the code.
- **English** for code, comments and docs.

## Releases

- `v0.1.0`: first working cluster (T1).
- `v0.2.0`: tests T2–T5 done.
- `v1.0.0`: submission.

```bash
git tag -a v0.1.0 -m "First working EKS + Karpenter Spot cluster (T1)" && git push origin v0.1.0
```
