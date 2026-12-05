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

### 2026-12-05 — S1 functional tests (T1–T5) — Rida (operator) + Claude Code (execution)

- Start (UTC): 11:23 (`make image`) — cluster 11:25:55 → deleted 12:49:29 — Duration: cluster lifetime 1:23:34
- `make leftovers` at start: ✅ nothing left
- Done:
  - `make image` (1.0.0 pushed to ECR), `make cluster` (20 min 38 s), `make monitoring` (2 min 36 s),
    `make karpenter` (35 s), `make deploy` = T1 (71 s);
  - T2 ×2 (SQS), T3 (AWS FIS), T4 (terminate), T5 (`inflate` 1 → 0), each from a steady state, with its
    availability report and event export before the next one;
  - export before deletion: Karpenter logs, full probe log, NodeClaim history, Prometheus time series of
    the 12 dashboard panels (`results/prometheus-S1.json`).
- Measurements (copied into docs/RESULTS.md): T1 NodeClaims Ready in 32/37 s; T2 100 % / 100 %
  (replacement Ready +41 s both runs); T3 100 % (old node gone 86 s after the notice); T4 99.82 % (1 failed
  request); T5 fallback node Ready in 37 s, removed by consolidation 112 s after `inflate=0`; savings 67.6 %.
- Issues met and how they were solved:
  - `make image`: `error saving credentials … The stub received bad data` (Docker Desktop's Windows
    credential store vs the large ECR token) → temporary `DOCKER_CONFIG` without credential store, deleted
    after the push (troubleshooting.md);
  - the previous day's `aws login` session was signed in as root: logged out, signed in again as the IAM user
    before the session (every script refuses root);
  - the T2/T3 replacements were Spot, not the On-Demand fallback that testing.md predicted; the fallback was
    shown by T5 (testing.md corrected).
- `make cleanup` result: ✅ nothing left (12:30:02 → 12:49:29, 19 min 27 s); second `make leftovers` at
  12:49:55: ✅. The tagging API still listed terminated instances, deleted volumes, ENIs and the subnet, closed
  Spot requests and instant-fleet records: all checked one by one, none billable.
- Estimated cost: ≈ $0.40 (control plane ~1.4 h, system node ~1.1 h, Spot nodes ~$0.03, fallback node
  ~$0.01, public IPv4 ~$0.02, FIS ~$0.10); real figure from Cost Explorer ≥ 24 h later.
- Cleanup verified (`make leftovers` ✅): yes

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
