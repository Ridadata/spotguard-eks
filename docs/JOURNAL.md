# Session journal

One entry per work session (newest first). It feeds the report's "difficulties and solutions" section, the
cost table and the timeline of each test. Never paste credentials, account IDs or full ARNs here.

## Template

```markdown
### YYYY-MM-DD — S<n> <goal> — <who>

- Start (UTC): HH:MM — End (UTC): HH:MM — Duration: h:mm
- `make leftovers` at start: ✅ / ❌ (details)
- Done:
  - ...
- Measurements (copied into docs/RESULTS.md): ...
- Issues met and how they were solved: ...
- `make cleanup` result: ✅ nothing left / ❌ (what remained, how it was fixed)
- Estimated cost: duration × 0.28 $/h + ~0.15 $ = ... $
- Cleanup verified (`make leftovers` ✅): yes / no
```

## Entries

### 2026-12-04 — S0 readiness checks (read-only) — Rida

- Start (UTC): 01:00 — End (UTC): 01:45 — Duration: 0:45 (approximate)
- `make leftovers` at start: ✅ nothing left
- Done:
  - workstation verified in WSL; profiles `ensah-login` / `ensah`; `make env-local`; `terraform.tfvars` from the example;
  - `make account-check`: 71 PASS, 1 FAIL, 0 BLOCKED; deployed IAM policies match the repository;
  - `make check`, `make tf-plan` (5 to add, no budget), `make costs` (live Spot prices).
- Measurements: none (no cluster yet).
- Issues met and how they were solved:
  - the eksctl install stopped: `grep Linux_amd64` also matched the SBOM checksum line → filter on `eksctl_Linux_amd64.tar.gz$` (docs/setup.md);
  - the account check did not understand the newer budget format (`Metrics`, no `CostTypes`) → it now reads the "Charge type" filter;
  - both console budgets include credits → `SpotGuard-Budget` must exclude them (owner, console).
- `make cleanup` result: not needed (nothing created)
- Estimated cost: $0 (read-only and dry-run calls; no Cost Explorer API)
- Cleanup verified (`make leftovers` ✅): yes
