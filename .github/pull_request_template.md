## What & why
<!-- 2–3 lines. The PR title follows Conventional Commits, e.g. `fix(scripts): make cleanup fail on leftovers` -->

## Type
- [ ] feat   - [ ] fix   - [ ] docs   - [ ] ci / chore / refactor / test

## Checklist
- [ ] CI is green (Python, Shell, Terraform, kubeconform, Docker)
- [ ] Changed scripts pass `bash -n` and `shellcheck`
- [ ] No secrets, account IDs, personal e-mails, kubeconfig, tfstate/tfplan or `results/` in the diff
- [ ] Every new billable AWS resource carries the tag `project=spotguard`
- [ ] New AWS resources are covered by `scripts/99-cleanup.sh` and `scripts/check-leftovers.sh`
- [ ] Docs in `docs/` and the README updated when behaviour, names or commands changed

## AWS impact / cost
- [ ] None
- [ ] Creates/changes AWS resources: what, estimated cost, how it is cleaned up

## Evidence (optional)
<!-- Command output or screenshots — no secrets, blur account IDs -->

## Review
Reviewed by the other team member, or self-merged after green CI while working solo.
