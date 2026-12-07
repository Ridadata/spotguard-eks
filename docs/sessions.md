# Session plans (S2: remaining tests, S3: video and screenshots)

| Session | Date | Status | Results |
|---|---|---|---|
| S1: T1–T5 | 2026-12-05 | ✅ done, cleanup verified | [RESULTS.md](RESULTS.md), [analysis-s1.md](analysis-s1.md) |
| S2: T2 run 3, T6 (+ T1 run 2, T5 replay, and a genuine Spot interruption R1) | 2026-12-06 | ✅ done, cleanup verified | [RESULTS.md](RESULTS.md), [analysis-s2.md](analysis-s2.md) |
| S3: video and screenshots | – | **optional**: only if the S2 recordings are not enough (see below) | – |

**Every planned measurement is done; no test is left.** The rules for any further session do not change:
- every `[$]` command needs an explicit "go" for that exact command (a list in one message is fine);
- cleanup is pre-approved with a hard stop;
- every session ends with `RESULT: nothing left. ✅`.

**Common start (no cluster, no cost):**
1. `aws login --profile ensah-login --remote`: sign in as the **IAM user** in a private browser window, never root.
2. `AWS_PROFILE=ensah aws sts get-caller-identity --query Arn --output text` must end with `:user/rida-spotguard`.
3. `source ./env.sh && make leftovers` must print `RESULT: nothing left. ✅`.
4. The image `spot-demo:1.0.0` is already in ECR (`aws ecr list-images --repository-name spotguard/spot-demo`):
   **no `make image` needed** unless the app changed. If you rebuild it in WSL, see the Docker credential row in
   [troubleshooting.md](troubleshooting.md).

**Common tools:**
- [`scripts/observe.sh`](../scripts/observe.sh) (read-only): `gate`, `watch`, `window`, `capture`, `nctimes`.
- [`scripts/export_prometheus.py`](../scripts/export_prometheus.py): export the dashboard series before deletion.
- `make analyze`: the figures, offline, after the session.

## Session 2: T2 run 3 and T6 autoscaling (≈ 80 min of cluster, ≈ $0.30)

> **Done on 2026-12-06.** It took 1 h 44 min of cluster lifetime instead of 85 min: the `make monitoring` retry
> took about 7 min, and the return to Spot after T6 was slower than planned (HPA stabilisation + consolidation,
> [analysis-s2.md §7](analysis-s2.md)). The plan below is kept as it was run.

**Goal:** a third T2 run, so the T2 median rests on 3 runs, and the optional T6 (HPA + Karpenter under load).
This time, take Grafana screenshots live.

| Clock (T = `make cluster`) | Step | Command (approval) | Typical duration | Why this wait |
|---|---|---|---|---|
| T → T+21 | Cluster | `make cluster` `[$]` | 20–21 min | EKS control plane + system node group (AWS) |
| T+21 → T+25 | Monitoring, Karpenter | `make monitoring` `[$]`, then `make karpenter` `[$]` | 3 + 1 min | Helm `--wait`; the ServiceMonitor CRD must exist before Karpenter |
| T+25 → T+28 | T1, run 2 (free extra measurement) | `make deploy` `[$]` | 2–3 min | 2 Spot nodes Ready (~35 s) + rollout |
| T+28 → T+30 | Baseline | `observe.sh gate`; open Grafana (`kubectl -n monitoring port-forward svc/kps-grafana 3000:80`) | ≥ 2 min | Probe only `OK`; a few Prometheus scrapes |
| T+30 → T+40 | **T2 run 3** | `observe.sh watch T2r3 &`, `make interrupt` `[$]`, `observe.sh window`, `make report SINCE=<t0>`, `observe.sh capture T2r3` | 8–10 min | Drain one pod at a time + replacement (~41 s) + 180 s of stability |
| T+40 → T+58 | **T6** load, scale-out, guardrail | `kubectl apply -f k8s/70-hpa.yaml` `[$]`, `kubectl -n demo scale deploy/load --replicas=4` `[$]` | ~8 min under load | metrics-server (15 s) + HPA sync (15 s) → up to 12 replicas; Karpenter adds an On-Demand node (the `spot` NodePool is full), the remaining pods stay `Pending`: **the limits act as a cost guardrail** |
| | T6 stop and return | `kubectl -n demo scale deploy/load --replicas=0` `[$]`, then `kubectl delete -f k8s/70-hpa.yaml` `[$]` and `kubectl -n demo scale deploy/spot-demo --replicas=6` `[$]` | ~8 min | The HPA scale-down stabilisation window (300 s), then consolidation removes the On-Demand node (`consolidateAfter` 1 min) |
| T+58 → T+63 | Export | `observe.sh capture final`, `python3 scripts/export_prometheus.py <start> <now> 15 results/prometheus-S2.json`, Karpenter and probe logs | 5 min | Data disappears with the cluster |
| T+63 → T+85 | **Cleanup** | `make cleanup` `[$]` (pre-approved; **hard stop T+1 h 50**) | 20 min | eksctl deletes the node group, the control plane and the VPC |

**What to measure in T6** (empty cells in RESULTS.md):
- HPA replicas over time (`watch-hpa-*.log`);
- Pending pods;
- nodes Spot / On-Demand;
- the time to the fallback node;
- the cost panel during the peak.

**Expected cost (CALCULATED, not measured):** control plane ~1.4 h ≈ $0.14, system node ≈ $0.09, Spot nodes ≈
$0.04, On-Demand fallback ~15 min ≈ $0.02, IPv4 ≈ $0.01, so **≈ $0.30**. No FIS.

## Session 3: video and screenshots (optional, ≈ 60–95 min of cluster, ≈ $0.30–0.45)

**Goal:** the 8–10 minute implementation video ([deliverables.md §4](deliverables.md)) and the screenshot
checklist ([deliverables.md §2](deliverables.md)). The numbers come from S1 and S2; S3 is for images only.

**Is S3 needed?** S2 was run with live Grafana and terminal captures at each checkpoint. Review those files
first. **Skip S3** if they contain:
- [ ] one interruption (T2 run 3, or R1) with the terminal panes and Grafana during and after;
- [ ] the On-Demand fallback (T5 or T6) and the return to Spot;
- [ ] T6: HPA replicas, Pending pods and the node count under load;
- [ ] the app page or the probe log showing `capacity=spot`;
- [ ] the cleanup result (`RESULT: nothing left. ✅`) and the empty consoles.

The figures in [figures/](figures/) replace missing Grafana screenshots (say so in the video). Run S3 only to
fill a gap, and then only the rows of the table below that cover it.

### Before the cluster (free)

These screenshots need no cluster. Take them first:

- [ ] `make account-check` output (the account ID is already masked)
- [ ] AWS console: the two budgets, the ECR repository with its image, the FIS experiment template
- [ ] GitHub: the repository tree, a green CI run, `make help` in the terminal
- [x] Cost Explorer: cost by service, daily, read 2026-12-07 (screenshots `13`, `14` in
  [figures/campaign/screenshots/](figures/campaign/screenshots/); *Purchase option* and tag filter not read)
- [ ] The figures of [analysis-s1.md](analysis-s1.md) (they replace the S1 Grafana screenshots that do not exist)

**Recording set-up:**
- Windows screen recorder (Snipping Tool, *Record*), 1920×1080. Select a region that leaves out the AWS
  console's top bar: the account menu shows the account ID.
- Terminal font 16–18 pt, `export PS1='$ '`, `./scripts/observe.sh panes` (4 read-only tmux panes).
- Browser tabs ready: Grafana (logged in **before** recording), EKS, EC2 instances filtered on
  `tag:project = spotguard`, CloudFormation, FIS.

### Recording run (cluster)

| Clock | Record | Screenshot | Video script |
|---|---|---|---|
| T | `make cluster` start (speed up ×20 in editing) | CloudFormation stacks while creating | 1:15–2:15 |
| T+21 | `kubectl get nodes`; `make monitoring`; `make karpenter`; `kubectl get nodepools,ec2nodeclasses`; `nodepools.yaml` excerpt | EKS cluster overview; `kubectl get nodes` before Karpenter | 2:15–3:00 |
| T+26 | `make deploy`: Pending pods, then Spot nodes in eks-node-viewer; the app page (`kubectl -n demo port-forward svc/spot-demo 8080:80`) | NodeClaims `-o wide`; EC2 console *Instance lifecycle = spot*; app page with the SPOT badge; eks-node-viewer with prices | 3:00–4:15 |
| T+32 | Grafana before the test | Grafana dashboard **before** | — |
| T+34 | **T2** with the 4 tmux panes, then `make report SINCE=<t0>` | Grafana **during** and **after**; Karpenter log `initiating delete from interruption message`; availability report | 4:15–6:30 |
| T+46 | *(Bonus)* **T3** with FIS, if time allows | FIS console timeline | — |
| T+58 | **T5**: `inflate` 1 then 0 | `on-demand` NodeClaim; Grafana cost panels | 6:30–7:15 |
| T+66 | Costs: Grafana savings %, `results/spot_vs_ondemand.png`, figure a4 | Karpenter Capacity dashboard | 7:15–8:15 |
| T+70 | Export (as in S2), then `make cleanup` (speed up ×20) | `RESULT: nothing left. ✅`; empty EC2, EKS and CloudFormation consoles | 8:15–9:00 |

- **Approvals:** `make cluster`, `make monitoring`, `make karpenter`, `make deploy`, `make interrupt`, the two
  `kubectl -n demo scale deploy/inflate` commands, optionally `make fis-interrupt`, and `make cleanup` with a
  **hard stop at T+2 h**.
- **Never on screen:** the account ID, the Grafana password, `~/.aws`, ECR URLs (blur them while editing).

### Shortest useful S3 (if a gap remains)

`make cluster` → `make monitoring` → `make karpenter` → `make deploy` → one `make interrupt` with the panes and
Grafana → `inflate` 1 then 0 → `make cleanup`: about 60 min of cluster, ≈ $0.30, no FIS.
