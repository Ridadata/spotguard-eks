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

### 2026-12-07 — Billing check (Cost Explorer, console, read-only) — Rida

- No AWS session, no cluster, nothing created. Cost Explorer read in the console by the operator.
- Done: daily cost by service for 2026-12-05 and 2026-12-06, exported as CSV, plus 2 screenshots
  ([data/campaign/billing/](data/campaign/billing/), [figures/campaign/screenshots/](figures/campaign/screenshots/)).
- Measurements (AWS-reported, before credits; account-level, rounded, provisional):
  - 2026-12-05 (S1): $0.25;
  - 2026-12-06 (S2): $0.37;
  - total $0.62, promotional credits $0.62, net $0.00.
- Compared with the calculation ($0.74): −$0.12, all on S1. There is no FIS line in the bill (−$0.10, cause not
  determined); the billed EKS hours match the control plane's life, not our eksctl window (−$0.017).
  Details in [analysis-s2.md §11](analysis-s2.md#11-calculated-vs-aws-reported-cost-campaign).
- Still open: the December invoice confirms or changes the provisional figures (and the FIS line).

### 2026-12-06 — S2 T2 run 3 + T6 autoscaling — Rida (operator) + Claude Code (execution)

- Start (UTC): cluster 00:32:28 → deleted, cleanup verified 02:16:18 — Duration: cluster lifetime 1:43:50
- `make leftovers` at start: ✅ nothing left; image `spot-demo:1.0.0` reused from ECR (no `make image`)
- Done:
  - `make cluster` (17 min 9 s), `make monitoring` (failed once, rerun OK), `make karpenter` (44 s),
    `make deploy` = T1 run 2 (71 s);
  - T2 run 3 (SQS), T5 replay (`inflate` 1 → 0), T6 (HPA + 4 load clients, then return), each from a
    steady state;
  - live Grafana and terminal captures by the operator at each checkpoint
    ([figures/s2/screenshots/](figures/s2/screenshots/), account ID blacked out where visible);
  - export before deletion: Prometheus series of the 12 panels + HPA series, Karpenter log, full probe log,
    events, NodeClaims, watch logs.
- Measurements (copied into docs/RESULTS.md):
  - T1 run 2: Ready in 38/39 s;
  - T2 run 3: 100 % (625/625), replacement Ready +33 s, old node gone +79 s;
  - **R1, a genuine AWS Spot reclaim during T6** (`instance-terminated-no-capacity`): 0 failed requests,
    replacement Ready 43 s after the notice, old node gone at +89 s;
  - T5 replay: fallback Ready in 41 s, removed 54 s after `inflate=0`;
  - T6: HPA 6 → 8 → 11; NodePool limits held with 2 pods Pending for about 16 min; 2 936 requests, 0 failed;
    back to 2 Spot / 0 On-Demand 12 min 43 s after the load stopped;
  - savings: 68.8 % on application nodes (steady state), 47.6 % during the T6 peak.
- Issues met and how they were solved:
  - `make monitoring`: `failed pre-install … http2: client connection lost` (transient API-server connection
    loss) → reran the same approved command, OK (troubleshooting.md);
  - the T6 poll loop waited for 12 replicas, which never came (pods without metrics count as 0 % for
    scale-up) → its 10-minute cap ended the hold; no measurement affected;
  - an unplanned real interruption hit the T2 run 3 replacement 14 min after its launch: handled
    automatically, analysed as R1 (analysis-s2.md §5).
- `make cleanup` result: ✅ nothing left (01:55:34 → 02:16:18, 20 min 44 s); second `make leftovers` 5 min
  later (02:21:22): ✅ nothing left
- Estimated cost: ≈ $0.37 (per resource lifetime, [analysis-s2.md](analysis-s2.md) §8); AWS-reported for
  2026-12-06: $0.37 before credits (Cost Explorer, provisional, read 2026-12-07).
- Cleanup verified (`make leftovers` ✅): yes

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
  (replacement Ready +41 s both runs); T3 100 % (old node gone 86 s after the notice); T4 99.82 % over the
  availability-report window (99.83 % over the fixed 300 s window; 1 failed request); T5 fallback node
  Ready in 37 s, removed by consolidation 112 s after `inflate=0`; savings 67.6 %.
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
- Estimated cost: ≈ $0.37 (recalculated per node lifetime in [analysis-s1.md](analysis-s1.md) §5); AWS-reported
  for 2026-12-05: $0.25 before credits (Cost Explorer, provisional, read 2026-12-07).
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
