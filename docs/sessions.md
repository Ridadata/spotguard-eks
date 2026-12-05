# Session plans (S2: remaining tests, S3: video and screenshots)

Session 1 (2026-12-05) ran T1–T5; its results are in [RESULTS.md](RESULTS.md) and [analysis-s1.md](analysis-s1.md).
The two sessions below complete the campaign. The rules do not change:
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

## Session 3: video and screenshots (≈ 80–95 min of cluster, ≈ $0.35–0.45)

**Goal:** the 8–10 minute implementation video ([deliverables.md §4](deliverables.md)) and the screenshot
checklist ([deliverables.md §2](deliverables.md)). The numbers come from S1 and S2; S3 is for images only.

### Before the cluster (free)

These screenshots need no cluster. Take them first:

- [ ] `make account-check` output (the account ID is already masked)
- [ ] AWS console: the two budgets, the ECR repository with its image, the FIS experiment template
- [ ] GitHub: the repository tree, a green CI run, `make help` in the terminal
- [ ] Cost Explorer (from 2026-12-06): cost by service and by *Purchase option*, filter `project = spotguard`
- [ ] The figures of [analysis-s1.md](analysis-s1.md) (they replace the S1 Grafana screenshots that do not exist)

**Recording set-up:**
- OBS at 1920×1080, 30 fps.
- Terminal font 16–18 pt, `export PS1='$ '`, tmux with 4 panes ([runbook.md](runbook.md)).
- Browser tabs ready: Grafana (logged in **before** recording), EKS, EC2 instances filtered on
  `tag:project = spotguard`, CloudFormation, FIS.
- **Crop the AWS console's top bar in OBS:** the account menu shows the account ID.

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

### Option: merge S2 and S3

One cluster instead of two saves about 25 minutes of cluster time and about $0.15. But a recording run mixes
narration and measurement, and a mistake on camera can spoil a measured run. **Recommended:** keep S2 (measure)
and S3 (film) separate.
