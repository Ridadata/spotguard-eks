#!/usr/bin/env python3
"""Offline analysis of a SpotGuard test session: no AWS call, no cluster needed.

Rebuilds the 12 Grafana dashboard panels from the exported Prometheus time series and draws the comparison
charts of the report, from the committed, ID-free dataset (docs/data/<session>/, described by its meta.json).

Usage:
    python3 scripts/analyze_session.py [--data docs/data/s1] [--out docs/figures/s1]
    python3 scripts/analyze_session.py --campaign docs/data/s1 docs/data/s2 [--out docs/figures/campaign]
                                       [--derived docs/data/campaign] [--billing docs/data/campaign/billing]

Every figure and table states its data class:
    MEASURED    taken as-is from the session exports (Prometheus series, probe log, Karpenter timestamps)
    CALCULATED  derived from measured data (durations, fixed-window availability) or from public list prices
    PROJECTION  a hypothetical configuration (10-node cluster), not something that ran
The AWS-reported billing figures (Cost Explorer export) are MEASURED by AWS: account-level, rounded, provisional.

Needs matplotlib for the figures (the venv in docs/setup.md); the computations alone use the standard library.
"""
import argparse
import csv
import datetime as dt
import json
import re
from pathlib import Path

WINDOW_S = 300  # fixed comparison window after t0, identical for every interruption test
LF = chr(10)    # CSV line ending: LF, so regenerated files are byte-identical to the committed ones
PROBE_LINE = re.compile(r"^(\d{2}):(\d{2}):(\d{2}) (OK|FAIL)(.*)$")
FIELD = re.compile(r"(\w+)=(\S+)")

# Reference palette (dataviz skill, light mode, validated): fixed slot order, never cycled.
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
CRITICAL = "#dc3c3d"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


# ------------------------------------------------------------------ parsing (pure, unit-tested)
def at(day, hhmmss):
    """'HH:MM:SS[.f]' on a given date -> aware UTC datetime (None for an empty string)."""
    if not hhmmss:
        return None
    h, m, s = hhmmss.split(":")
    sec = float(s)
    return dt.datetime.combine(day, dt.time(int(h), int(m), int(sec), int(round((sec % 1) * 1e6))),
                               tzinfo=dt.timezone.utc)


def parse_prober(lines, day):
    """Probe log -> list of dicts {ts, ok, node, capacity, type}. Lines that are not probe results are skipped."""
    records = []
    for line in lines:
        m = PROBE_LINE.match(line.strip())
        if not m:
            continue
        ts = dt.datetime.combine(day, dt.time(int(m.group(1)), int(m.group(2)), int(m.group(3))),
                                 tzinfo=dt.timezone.utc)
        fields = dict(FIELD.findall(m.group(5)))
        records.append({"ts": ts, "ok": m.group(4) == "OK", "node": fields.get("node", "").replace(".ec2.internal", ""),
                        "capacity": fields.get("capacity"), "type": fields.get("type")})
    return records


def availability(records, start, end):
    """(requests, failures, availability %) for start <= ts < end; availability is None without requests."""
    window = [r for r in records if start <= r["ts"] < end]
    fails = sum(not r["ok"] for r in window)
    pct = None if not window else 100.0 * (len(window) - fails) / len(window)
    return len(window), fails, pct


def read_csv(path, encoding="utf-8"):
    with open(path, newline="", encoding=encoding) as f:
        return list(csv.DictReader(f))


def interruption_metrics(row, day, records):
    """Durations (s) from the measured milestones of one interruption test, plus fixed-window availability."""
    t = {k: at(day, row[k]) for k in ("t0", "notice", "t1", "t2", "t3", "t4", "report_end")}

    def secs(a, b):
        return None if t[a] is None or t[b] is None else round((t[b] - t[a]).total_seconds(), 1)

    req, fails, pct = availability(records, t["t0"], t["t0"] + dt.timedelta(seconds=WINDOW_S))
    return {
        "test": f'{row["test"]} run {row["run"]}' if row["test"] == "T2" else row["test"],
        "trigger": row["trigger"], "message_kind": row["message_kind"],
        "notice_s": secs("t0", "notice"),
        "detection_s": secs("t0", "t1"), "notice_to_ready_s": secs("notice", "t2") if t["notice"] else None,
        "replacement_ready_s": secs("t0", "t2"), "pods_restored_s": secs("t0", "t3"),
        "old_node_gone_s": secs("t0", "t4"),
        "notice_to_old_node_gone_s": secs("notice", "t4") if t["notice"] else None,
        "replacement": f'{row["replacement_type"]} {row["replacement_capacity"]}',
        "window_requests": req, "window_failures": fails,
        "window_availability_pct": None if pct is None else round(pct, 2),
        # As printed by availability-report.sh during the session (MEASURED; window t0 -> report time).
        # Empty when no report was run (R1: a real interruption in the middle of T6).
        "reported_requests": _num(row.get("report_requests"), int),
        "reported_failures": _num(row.get("report_failures"), int),
        "reported_availability_pct": _num(row.get("report_availability_pct"), float),
    }


def _num(text, kind):
    return kind(text) if text not in (None, "") else None


def real_notice(metrics_row):
    """True when EC2 itself sent the 2-minute notice (FIS or a genuine reclaim), so the instance goes away
    120 s after it; a simulated SQS message has no reclaim behind it."""
    return metrics_row["notice_s"] is not None and not metrics_row["trigger"].startswith("SQS")


def load_prometheus(path):
    """Exported dashboard series -> list of panels {title, series: [{name, times, values}]}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    panels = []
    for p in data["panels"]:
        series = []
        for target in p["targets"]:
            legend = target.get("legend", "")
            for s in target.get("series", []):
                name = re.sub(r"\{\{(\w+)\}\}", lambda m: s["metric"].get(m.group(1), ""), legend) or p["title"]
                name = name.replace("label_karpenter_sh_capacity_type", "").replace("—", "-")
                series.append({"name": name, "times": [dt.datetime.fromtimestamp(v[0], dt.timezone.utc) for v in s["values"]],
                               "values": [float(v[1]) for v in s["values"]]})
        panels.append({"title": p["title"], "series": series})
    return panels


def value_at(series, when, max_gap_s=None):
    """Value of the series sample closest to `when` (None for an empty series, or when the closest sample is
    more than max_gap_s away: Prometheus returns no sample while a series does not exist)."""
    if not series["times"]:
        return None
    i = min(range(len(series["times"])), key=lambda k: abs((series["times"][k] - when).total_seconds()))
    if max_gap_s is not None and abs((series["times"][i] - when).total_seconds()) > max_gap_s:
        return None
    return series["values"][i]


def pods_below_desired(panels, start, end):
    """(min available pods, seconds below desired) in [start, end), at the 15 s Prometheus resolution."""
    pods = next(p for p in panels if p["title"] == "spot-demo pods available")
    avail = next(s for s in pods["series"] if s["name"] == "available")
    desired = next(s for s in pods["series"] if s["name"] == "desired")
    pts = [(t, v, value_at(desired, t)) for t, v in zip(avail["times"], avail["values"]) if start <= t < end]
    if not pts:
        return None, None
    below = sum(1 for _, v, d in pts if d is not None and v < d)
    return int(min(v for _, v, _ in pts)), below * 15


def load_hpa(path):
    """HPA export (name -> {query, series}) -> name -> {times, values} of its first series (single-series queries)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    for name, q in data.items():
        if len(q["series"]) != 1:
            continue
        v = q["series"][0]["values"]
        out[name] = {"name": name, "times": [dt.datetime.fromtimestamp(x[0], dt.timezone.utc) for x in v],
                     "values": [float(x[1]) for x in v]}
    return out


def t6_summary(hpa, panels, records, start, end, step_s=15):
    """Autoscaling run [start, end): peaks and durations at the Prometheus step, plus probe availability."""
    def window(series):
        return [(t, v) for t, v in zip(series["times"], series["values"]) if start <= t < end]

    desired, pending = window(hpa["hpa_desired_replicas"]), window(hpa["pods_pending"])
    nodes = next(p for p in panels if p["title"] == "Karpenter nodes by capacity type")
    od = next((window(s) for s in nodes["series"] if s["name"] == "on-demand"), [])
    req, fails, pct = availability(records, start, end)
    return {
        "max_desired_replicas": int(max(v for _, v in desired)),
        "max_pending_pods": int(max((v for _, v in pending), default=0)),
        "pending_s": step_s * sum(1 for _, v in pending if v > 0),
        "max_on_demand_nodes": int(max((v for _, v in od), default=0)),
        "on_demand_node_s": step_s * sum(1 for _, v in od if v > 0),
        "requests": req, "failures": fails, "availability_pct": None if pct is None else round(pct, 2),
    }


def campaign_t2(metrics):
    """Mean / min / max of each milestone over the T2 runs (CALCULATED)."""
    runs = [m for m in metrics if m["test"].startswith("T2 run")]
    rows = []
    for key in ("detection_s", "replacement_ready_s", "pods_restored_s", "old_node_gone_s"):
        vals = [m[key] for m in runs]
        rows.append({"milestone": key, "runs": len(vals), "mean": round(sum(vals) / len(vals), 1),
                     "min": min(vals), "max": max(vals)})
    return rows


def cost_breakdown(app_spot_h, app_od_h, list_prices):
    """Hourly cost of the whole cluster with the measured application-node cost (Spot) vs the same capacity
    On-Demand; fixed items come from public list prices (CALCULATED)."""
    fixed = {r["item"]: float(r["usd_per_hour"]) for r in list_prices}
    spot_total = sum(fixed.values()) + app_spot_h
    od_total = sum(fixed.values()) + app_od_h
    return {"fixed": fixed, "app_spot_h": app_spot_h, "app_od_h": app_od_h,
            "app_saving_pct": 100 * (1 - app_spot_h / app_od_h),
            "total_spot_h": spot_total, "total_od_h": od_total,
            "total_saving_pct": 100 * (1 - spot_total / od_total)}


# ------------------------------------------------------------------ figures (matplotlib)
EKSCTL_LINE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) ")
CLUSTER_STACK = r'stack "eksctl-[\w-]+-cluster"'
EKS_SERVICE = "Elastic Container Service for Kubernetes"


def control_plane_window(create_lines, delete_lines):
    """EKS control-plane milestones from the eksctl logs (MEASURED, to the second, UTC).

    create_start: the cluster stack is deployed; created: first log line after the last wait on that stack;
    delete_start: the cluster stack deletion starts; deleted: "all cluster resources were deleted".
    """
    def stamped(lines):
        for line in lines:
            m = EKSCTL_LINE.match(line)
            if m:
                yield dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc), line
    w, last_wait = {}, None
    create = list(stamped(create_lines))
    for i, (t, line) in enumerate(create):
        if re.search("deploying " + CLUSTER_STACK, line):
            w["create_start"] = t
        elif re.search("waiting for CloudFormation " + CLUSTER_STACK, line):
            last_wait = i
    if last_wait is not None and last_wait + 1 < len(create):
        w["created"] = create[last_wait + 1][0]
    for t, line in stamped(delete_lines):
        if re.search("will delete " + CLUSTER_STACK, line):
            w["delete_start"] = t
        elif "all cluster resources were deleted" in line:
            w["deleted"] = t
    return w


def billing_by_day(rows):
    """Cost Explorer CSV export (daily, by service; read it as utf-8-sig, it starts with a BOM)
    -> {day: {service: usd}}; the 'Service total' row is skipped."""
    days = {}
    for r in rows:
        r = {k.replace("($)", ""): v for k, v in r.items()}
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["Service"]):
            days[r["Service"]] = {k: float(v or 0) for k, v in r.items() if k != "Service"}
    return days


def _hours(a, b):
    return (b - a).total_seconds() / 3600


def reconcile_costs(calculated, billed, windows, eks_usd_h=0.10):
    """Calculated (published) vs AWS-reported cost per session, split into EKS, FIS and the rest.

    calculated: rows of calculated-costs.csv; billed: billing_by_day(); windows: {session: control_plane_window()}.
    The EKS hours implied by the bill are compared with the control-plane windows of the eksctl logs.
    """
    rows = []
    for session in dict.fromkeys(r["session"] for r in calculated):
        items = [r for r in calculated if r["session"] == session]
        day = items[0]["billing_day"]
        b = billed[day]

        def calc(service):
            return round(sum(float(r["usd"]) for r in items if r["service"] == service), 4)

        fis = round(sum((v for k, v in b.items() if "Fault Injection" in k), 0.0), 4)
        total_c, total_r = calc("Total"), round(b["Total costs"], 4)
        eks_c, eks_r = calc("EKS"), round(b.get(EKS_SERVICE, 0.0), 4)
        w = windows[session]
        rows.append({
            "session": session, "billing_day": day,
            "calculated_usd": total_c, "aws_reported_usd": total_r, "difference_usd": round(total_r - total_c, 4),
            "calculated_eks_usd": eks_c, "aws_reported_eks_usd": eks_r, "eks_difference_usd": round(eks_r - eks_c, 4),
            "calculated_fis_usd": calc("FIS"), "aws_reported_fis_usd": fis,
            "fis_difference_usd": round(fis - calc("FIS"), 4),
            "calculated_rest_usd": round(total_c - eks_c - calc("FIS"), 4),
            "aws_reported_rest_usd": round(total_r - eks_r - fis, 4),
            "rest_difference_usd": round((total_r - eks_r - fis) - (total_c - eks_c - calc("FIS")), 4),
            "eks_hours_implied_by_bill": round(eks_r / eks_usd_h, 3),
            "cp_hours_create_start_to_deleted": round(_hours(w["create_start"], w["deleted"]), 3),
            "cp_hours_created_to_delete_start": round(_hours(w["created"], w["delete_start"]), 3),
            "cp_hours_created_to_deleted": round(_hours(w["created"], w["deleted"]), 3),
        })
    return rows


def _style(plt):
    plt.rcParams.update({
        "figure.dpi": 100, "savefig.dpi": 300, "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold",
        "axes.edgecolor": "#bdbdbd", "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
        "axes.spines.right": False, "legend.frameon": False, "text.color": INK, "lines.linewidth": 1.8,
    })


def _markers(ax, day, markers, label=True):
    for name, hhmmss in markers:
        x = at(day, hhmmss)
        ax.axvline(x, color="#9e9e9e", linewidth=0.7, linestyle=(0, (3, 3)), zorder=0)
        if label and name:
            ax.annotate(name, (x, 1.0), xycoords=("data", "axes fraction"), xytext=(2, -2),
                        textcoords="offset points", fontsize=6.5, color=INK2, va="top")


def _timeaxis(ax, mdates):
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=dt.timezone.utc))
    ax.set_xlabel("time (UTC)")


def _footer(fig, text):
    fig.text(0.01, 0.005, text, fontsize=6.5, color=INK2, ha="left", va="bottom")


def plot_dashboard(panels, meta, day, out, plt, mdates):
    """One figure per Grafana panel + an overview grid. Stat panels are drawn over time with their last value."""
    colors = {"spot": BLUE, "on-demand": ORANGE}
    order = [BLUE, ORANGE, AQUA, YELLOW]
    markers = meta["markers"]
    names = []
    for idx, p in enumerate(panels, start=1):
        fig, ax = plt.subplots(figsize=(7.5, 2.8))
        _draw_panel(ax, p, colors, order, mdates, day, markers)
        _footer(fig, f"MEASURED: Prometheus export of the SpotGuard dashboard query, 15 s step, {meta['session']}"
                f" ({meta['day']}). Dashed lines: test triggers.")
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        name = f"d{idx:02d}-{re.sub(r'[^a-z0-9]+', '-', p['title'].lower()).strip('-')[:40]}.png"
        fig.savefig(out / "dashboard" / name)
        plt.close(fig)
        names.append(name)
    fig, axes = plt.subplots(6, 2, figsize=(11, 16.5), gridspec_kw={"hspace": 0.75, "wspace": 0.18})
    for ax, p in zip(axes.flat, panels):
        _draw_panel(ax, p, colors, order, mdates, day, markers, compact=True)
    fig.suptitle(f"SpotGuard dashboard rebuilt from the measured Prometheus series ({meta['session']}, {meta['day']})",
                 fontsize=12, fontweight="bold")
    _footer(fig, "MEASURED: 12 dashboard queries exported from Prometheus (15 s step), time in UTC. Dashed lines: "
                 f"{meta['marker_note']}.")
    fig.subplots_adjust(left=0.06, right=0.98, top=0.95, bottom=0.04)
    fig.savefig(out / "dashboard-overview.png")
    plt.close(fig)
    return names


STAT_PANELS = ("Spot nodes", "On-Demand nodes (Karpenter fallback)", "System nodes (On-Demand)",
               "Karpenter node cost ($/h)", "Same capacity at On-Demand price ($/h)", "Savings (%)")
STEP_PANELS = ("Spot nodes", "On-Demand nodes (Karpenter fallback)", "System nodes (On-Demand)",
               "Karpenter nodes by capacity type", "spot-demo pods available")
RATE_PANELS = ("Interruption messages received by Karpenter (SQS)", "Nodes disrupted by Karpenter (reason)",
               "Nodes created / terminated by Karpenter")
SINGLE_COLOR = {"On-Demand nodes (Karpenter fallback)": ORANGE, "System nodes (On-Demand)": AQUA,
                "Same capacity at On-Demand price ($/h)": ORANGE}


def _draw_panel(ax, p, colors, order, mdates, day, markers, compact=False):
    title = p["title"]
    series = p["series"]
    for i, s in enumerate(series):
        name = s["name"].strip()
        if len(series) == 1:
            color = SINGLE_COLOR.get(title, BLUE)
        else:
            color = colors.get(name, order[i] if i < len(order) else INK2)
        if title in STEP_PANELS:
            ax.step(s["times"], s["values"], where="post", color=color, label=name)
        else:
            ax.plot(s["times"], s["values"], color=color, label=name)
    _markers(ax, day, markers, label=not compact)
    if title in STAT_PANELS and series and series[0]["values"]:
        last = series[0]["values"][-1]
        fmt = "{:.4f}" if "$" in title else ("{:.1f}" if "%" in title else "{:.0f}")
        title = f"{title} | last value {fmt.format(last)}"
    if p["title"] in RATE_PANELS:
        ax.set_ylabel("increase() over window")
    ax.set_title(title, loc="left", fontsize=9 if compact else 10)
    ax.set_ylim(bottom=0)
    _timeaxis(ax, mdates)
    if compact:
        ax.set_xlabel("")
    if len(series) > 1:  # legend below the plot: never on top of the lines
        ax.legend(fontsize=6.5 if compact else 7, loc="upper left", ncol=min(len(series), 4),
                  bbox_to_anchor=(0, -0.13 if compact else -0.3), handlelength=1.5, columnspacing=1.0)


SHORT_TRIGGER = {"SQS-simulated interruption": "T2 SQS", "AWS FIS real interruption": "T3 FIS",
                 "Real AWS Spot interruption (no capacity)": "R1 real", "Termination without notice": "T4 terminate"}


def _trigger_list(metrics, notice):
    names = []
    for m in metrics:
        n = SHORT_TRIGGER.get(m["trigger"], m["trigger"])
        if (m["message_kind"] != "instance_terminated") == notice and n not in names:
            names.append(n)
    return ", ".join(names)


def plot_availability(metrics, out, plt, name="a1-availability-t2-t3-t4.png", footer=""):
    """Failed requests (bars from zero) and availability (dot plot) per interruption test, fixed 300 s window."""
    labels = [m["test"] for m in metrics]
    fails = [m["window_failures"] for m in metrics]
    avail = [m["window_availability_pct"] for m in metrics]
    notice = [m["message_kind"] != "instance_terminated" for m in metrics]
    colors = [BLUE if n else ORANGE for n in notice]
    wide = len(metrics) > 4
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.5 if wide else 7.5, 3.3 if wide else 2.9),
                                 gridspec_kw={"width_ratios": [1.3 if wide else 1, 1.3]})
    bars = a1.bar(labels, fails, color=colors, width=0.55)
    if wide:
        a1.tick_params(axis="x", labelsize=7.5)
    for b, f, m in zip(bars, fails, metrics):
        a1.annotate(f"{f} / {m['window_requests']}", (b.get_x() + b.get_width() / 2, f), xytext=(0, 3),
                    textcoords="offset points", ha="center", fontsize=8)
    a1.set_title("Failed requests (first 300 s after t0)", loc="left")
    a1.set_ylabel("failed requests")
    a1.set_ylim(0, max(fails + [1]) * 1.6)
    a2.scatter(avail, labels, color=colors, s=60, zorder=3)
    for x, y in zip(avail, labels):
        a2.annotate(f"{x:.2f} %", (x, y), xytext=(-10, 0), textcoords="offset points", fontsize=8, ha="right",
                    va="center")
    a2.axvline(99.9, color=INK2, linewidth=0.8, linestyle=(0, (4, 2)))
    a2.annotate("target 99.9 %", (99.9, 0), xycoords=("data", "axes fraction"), xytext=(3, 3),
                textcoords="offset points", fontsize=7, color=INK2)
    a2.set_xlim(99.5, 100.08)
    a2.set_title("Availability (axis from 99.5 %)", loc="left")
    a2.set_xlabel("availability (%)")
    a2.invert_yaxis()
    a2.grid(axis="y", visible=False)
    from matplotlib.patches import Patch
    handles = [Patch(color=BLUE, label=f"2-minute notice used by Karpenter ({_trigger_list(metrics, True)})")]
    if any(not n for n in notice):
        handles.append(Patch(color=ORANGE, label=f"no notice ({_trigger_list(metrics, False)})"))
    fig.legend(handles=handles, loc="upper center", ncol=2, fontsize=7.5, bbox_to_anchor=(0.5, 1.0))
    _footer(fig, "CALCULATED from the MEASURED probe log (about 2 requests/s): every test counted over the same 300 s"
                 " window after t0." + footer)
    fig.tight_layout(rect=(0, 0.05, 1, 0.92))
    fig.savefig(out / name)
    plt.close(fig)


MILESTONE_FOOTER = ("MEASURED timestamps (Karpenter logs, watch logs); durations CALCULATED. T3: t0 = FIS start, the notice"
                    " reached Karpenter at +25 s.")


def plot_milestones(metrics, out, plt, name="a2-interruption-milestones.png", footer=MILESTONE_FOOTER):
    """Milestones after t0 for each interruption test (seconds)."""
    fig, ax = plt.subplots(figsize=(7.5, 3.0))
    rows = list(reversed(metrics))
    for y, m in enumerate(rows):
        d, r, p = m["detection_s"], m["replacement_ready_s"], m["pods_restored_s"]
        ax.barh(y, d, color=YELLOW, height=0.5, label="t0 -> t1 message received, node tainted" if y == 0 else None)
        ax.barh(y, r - d, left=d, color=BLUE, height=0.5, label="t1 -> t2 replacement node Ready" if y == 0 else None)
        ax.barh(y, p - r, left=r, color=AQUA, height=0.5, label="t2 -> t3 last pod Running" if y == 0 else None)
        ax.scatter(m["old_node_gone_s"], y, marker="D", s=36, color=INK, zorder=4,
                   label="t4 old node gone" if y == 0 else None)
        ax.annotate(f"{p:.0f} s", (p, y), xytext=(4, -3), textcoords="offset points", fontsize=8)
        if real_notice(m):
            deadline = m["notice_s"] + 120
            ax.plot([deadline, deadline], [y - 0.35, y + 0.35], color=CRITICAL, linewidth=1.6)
            ax.annotate("EC2 reclaim\n(notice + 120 s)", (deadline, y + 0.35), xytext=(3, -2),
                        textcoords="offset points", fontsize=6.5, color=INK2, va="top")
    ax.set_yticks(range(len(rows)), [f"{m['test']}\n({m['message_kind']})" for m in rows], fontsize=8)
    ax.set_xlabel("seconds after t0 (trigger)")
    ax.set_title("Interruption handling milestones", loc="left")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, 160)
    ax.legend(fontsize=7, loc="upper left", ncol=2, bbox_to_anchor=(0, -0.2))
    _footer(fig, footer)
    fig.set_size_inches(7.5, 3.6 if len(rows) <= 4 else 4.6)
    fig.tight_layout(rect=(0, 0.04 * (footer.count(LF) + 1), 1, 1))
    fig.savefig(out / name)
    plt.close(fig)


def plot_traffic(rows, records, day, out, plt):
    """Requests per 10 s around each t0, by node role (interrupted / surviving / replacement) and failures."""
    fig, axes = plt.subplots(len(rows), 1, figsize=(7.5, 1.9 * len(rows) + (0.4 if len(rows) < 3 else 0)),
                             sharex=True, squeeze=False)
    axes = axes[:, 0]
    edges = list(range(-60, WINDOW_S, 10))
    fallback = any(r.get("fallback_node") for r in rows)
    layers = [("surviving node", BLUE), ("interrupted node", ORANGE), ("replacement node", AQUA)]
    if fallback:
        layers.append(("On-Demand fallback node", YELLOW))
    layers.append(("failed", CRITICAL))
    for ax, row in zip(axes, rows):
        t0 = at(day, row["t0"])
        roles = {row["target_node"]: "interrupted node", row["survivor_node"]: "surviving node",
                 row["replacement_node"]: "replacement node"}
        if row.get("fallback_node"):
            roles[row["fallback_node"]] = "On-Demand fallback node"
        stacks = {k: [0] * len(edges) for k, _ in layers}
        for r in records:
            off = (r["ts"] - t0).total_seconds()
            if -60 <= off < WINDOW_S:
                i = int((off + 60) // 10)
                key = "failed" if not r["ok"] else roles.get(r["node"], "surviving node")
                stacks[key][i] += 1
        bottom = [0] * len(edges)
        for key, color in layers:
            ax.bar(edges, stacks[key], bottom=bottom, width=9, align="edge", color=color, label=key,
                   edgecolor="white", linewidth=0.4)
            bottom = [b + v for b, v in zip(bottom, stacks[key])]
        for mark in ("t1", "t2", "t3", "t4"):
            x = (at(day, row[mark]) - t0).total_seconds()
            ax.axvline(x, color=INK2, linewidth=0.7, linestyle=(0, (3, 3)))
            ax.annotate(mark, (x, 1.0), xycoords=("data", "axes fraction"), xytext=(2, -2),
                        textcoords="offset points", fontsize=6.5, color=INK2, va="top")
        name = f'{row["test"]}{"." + row["run"] if row["test"] == "T2" else ""} - {row["trigger"]}'
        fails = sum(stacks["failed"])
        ax.set_title(f"{name}{'  (' + str(fails) + ' failed)' if fails else ''}", loc="left", fontsize=9)
        ax.set_ylabel("req / 10 s")
        ax.grid(axis="x", visible=False)
    axes[0].legend(fontsize=7, ncol=len(layers), loc="lower left", bbox_to_anchor=(0, 1.18))
    axes[-1].set_xlabel("seconds after t0")
    _footer(fig, "MEASURED: every probe request (about 2/s) by the node that answered; red = failed request. Dashed: milestones t1-t4.")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out / "a3-traffic-around-interruptions.png")
    plt.close(fig)


def plot_costs(cost, out, plt):
    """Application-node cost (measured) vs whole-cluster cost (calculated), Spot design vs all On-Demand."""
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.5, 3.2), gridspec_kw={"width_ratios": [1, 1.4]})
    labels = ["Spot (as run)", "Same capacity\nOn-Demand"]
    vals = [cost["app_spot_h"], cost["app_od_h"]]
    bars = a1.bar(labels, vals, color=[BLUE, ORANGE], width=0.55)
    for b, v in zip(bars, vals):
        a1.annotate(f"${v:.4f}/h", (b.get_x() + b.get_width() / 2, v), xytext=(0, 3), textcoords="offset points",
                    ha="center", fontsize=8)
    a1.set_title(f"Application nodes: -{cost['app_saving_pct']:.1f} %", loc="left")
    a1.set_ylabel("$ per hour")
    a1.set_ylim(0, max(vals) * 1.3)
    a1.grid(axis="x", visible=False)
    fixed = cost["fixed"]
    comps = [("EKS control plane", fixed["EKS control plane (standard support)"], "#9e9e9e"),
             ("System node t3.large", fixed["System node t3.large On-Demand"], "#bdbdbd"),
             ("Public IPv4 + EBS", fixed["Public IPv4 addresses"] + fixed["EBS gp3 root volumes"], "#d9d9d9")]
    for x, app, app_color in ((0, cost["app_spot_h"], BLUE), (1, cost["app_od_h"], ORANGE)):
        bottom = 0
        for name, v, color in comps:
            a2.bar(x, v, bottom=bottom, color=color, width=0.55, edgecolor="white", linewidth=1,
                   label=name if x == 0 else None)
            bottom += v
        a2.bar(x, app, bottom=bottom, color=app_color, width=0.55, edgecolor="white", linewidth=1,
               label="application nodes (Spot / On-Demand)" if x == 0 else None)
        a2.annotate(f"${bottom + app:.4f}/h", (x, bottom + app), xytext=(0, 3), textcoords="offset points",
                    ha="center", fontsize=8)
    a2.set_xticks([0, 1], labels)
    a2.set_title(f"Whole cluster: -{cost['total_saving_pct']:.1f} %", loc="left")
    a2.set_ylim(0, cost["total_od_h"] * 1.3)
    a2.legend(fontsize=6.5, loc="upper left")
    a2.grid(axis="x", visible=False)
    _footer(fig, "Application nodes: MEASURED (Karpenter price estimates, dashboard query, 2 x .large). Fixed items: CALCULATED"
                 " from AWS list prices (us-east-1).")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out / "a4-cost-application-vs-cluster.png")
    plt.close(fig)


def plot_prices(prices, out, plt):
    """Spot vs On-Demand hourly price per instance type (MEASURED by `make costs`), report colours."""
    rows = [r for r in prices if r["on_demand_usd_h"] and r["spot_avg_usd_h"]]
    fig, ax = plt.subplots(figsize=(7.5, 3.0))
    x = range(len(rows))
    od = [float(r["on_demand_usd_h"]) for r in rows]
    spot = [float(r["spot_avg_usd_h"]) for r in rows]
    ax.bar([i - 0.19 for i in x], od, width=0.36, color=ORANGE, label="On-Demand (list price)")
    ax.bar([i + 0.19 for i in x], spot, width=0.36, color=BLUE, label="Spot (average over the zones)")
    for i, r in zip(x, rows):
        ax.annotate(f"-{float(r['saving_avg_pct']):.0f} %", (i + 0.19, float(r["spot_avg_usd_h"])), xytext=(0, 2),
                    textcoords="offset points", ha="center", fontsize=7, color=INK)
    ax.set_xticks(list(x), [r["instance_type"] for r in rows], rotation=30, ha="right", fontsize=8)
    ax.set_ylabel("$ per hour")
    ax.set_title("Spot vs On-Demand price per instance type (us-east-1)", loc="left")
    ax.grid(axis="x", visible=False)
    ax.legend(fontsize=7.5, loc="upper left")
    _footer(fig, "MEASURED on 2026-12-04 by make costs (read-only): On-Demand list price, Spot price history"
                 " averaged over the zones, us-east-1.")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out / "a0-spot-vs-on-demand-prices.png")
    plt.close(fig)


def plot_billing(recon, credits, out, plt):
    """Calculated (published) vs AWS-reported cost per session, and the largest gap split into its parts."""
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.5, 3.4), gridspec_kw={"width_ratios": [1, 1.35]})
    x = range(len(recon))
    calc = [r["calculated_usd"] for r in recon]
    rep = [r["aws_reported_usd"] for r in recon]
    for dx, vals, color, label in ((-0.19, calc, YELLOW, "Calculated (published estimate)"),
                                   (0.19, rep, AQUA, "AWS-reported (Cost Explorer)")):
        bars = a1.bar([i + dx for i in x], vals, width=0.36, color=color, label=label)
        for b, v in zip(bars, vals):
            a1.annotate(f"${v:.2f}", (b.get_x() + b.get_width() / 2, v), xytext=(0, 2), textcoords="offset points",
                        ha="center", fontsize=7.5, color=INK)
    a1.set_xticks(list(x), [f"{r['session']}\n{r['billing_day']}" for r in recon], fontsize=8)
    a1.set_ylabel("$ per session (before credits)")
    a1.set_ylim(0, max(calc + rep) * 1.45)
    a1.set_title("Cost per session", loc="left")
    a1.legend(fontsize=6.5, loc="upper left")
    a1.grid(axis="x", visible=False)

    r = max(recon, key=lambda row: abs(row["difference_usd"]))
    steps = [("FIS: no line\nin the bill", r["fis_difference_usd"]),
             (f"EKS: {r['eks_hours_implied_by_bill']:.2f} h\nbilled, not "
              f"{r['cp_hours_create_start_to_deleted']:.2f}", r["eks_difference_usd"]),
             ("EC2, IPv4,\nEBS, other", r["rest_difference_usd"])]
    level = r["calculated_usd"]
    a2.bar(0, level, width=0.6, color=YELLOW)
    a2.annotate(f"${level:.2f}", (0, level), xytext=(0, 2), textcoords="offset points", ha="center", fontsize=7.5)
    for i, (name, delta) in enumerate(steps, start=1):
        a2.bar(i, abs(delta), bottom=min(level, level + delta), width=0.6, color="#bdbdbd")
        a2.plot([i - 1.3, i + 0.3], [level, level], color=INK2, linewidth=0.6, linestyle=(0, (2, 2)))
        a2.annotate(f"{'+' if delta >= 0 else '-'}${abs(delta):.3f}", (i, max(level, level + delta)), xytext=(0, 2),
                    textcoords="offset points", ha="center", fontsize=7.5, color=INK)
        level += delta
    end = len(steps) + 1
    a2.plot([end - 1.3, end + 0.3], [level, level], color=INK2, linewidth=0.6, linestyle=(0, (2, 2)))
    a2.bar(end, r["aws_reported_usd"], width=0.6, color=AQUA)
    a2.annotate(f"${r['aws_reported_usd']:.3f}", (end, r["aws_reported_usd"]), xytext=(0, 2),
                textcoords="offset points", ha="center", fontsize=7.5)
    a2.set_xticks(range(end + 1), ["Calculated"] + [s[0] for s in steps] + ["AWS-\nreported"], fontsize=7)
    a2.set_ylim(0, r["calculated_usd"] * 1.2)
    a2.set_title(f"{r['session']}: the ${abs(r['difference_usd']):.2f} gap, by service", loc="left")
    a2.grid(axis="x", visible=False)
    c, usd = credits[0], lambda v: r"\$" + f"{float(v):.2f}"  # escaped: two "$" would start matplotlib math text
    _footer(fig, f"Campaign: calculated {usd(sum(calc))}; AWS-reported {usd(c['charges_before_credits_usd'])} before"
                 f" credits, credits -{usd(c['credits_usd'])}, net {usd(c['net_usd'])}." + LF +
                 "Calculated: estimates published before billing (rounded). AWS-reported: Cost Explorer, daily by service,"
                 " charges before credits," + LF + "account-level (not filtered on the project tag), rounded, provisional"
                 " (billing month still open); read on 2026-12-07.")
    fig.tight_layout(rect=(0, 0.12, 1, 1))
    fig.savefig(out / "c3-cost-calculated-vs-aws-reported.png")
    plt.close(fig)


def plot_projection(projection, out, plt):
    fig, ax = plt.subplots(figsize=(7.5, 2.6))
    names = [r["scenario"] for r in projection]
    vals = [float(r["cluster_usd_month"]) for r in projection]
    colors = [ORANGE, BLUE, AQUA][:len(vals)]
    bars = ax.barh(names, vals, color=colors, height=0.5)
    for b, v, r in zip(bars, vals, projection):
        pct = float(r['saving_on_nodes_pct'])
        note = "baseline" if pct == 0 else f"nodes -{pct:.1f} %"
        ax.annotate(f"${v:,.0f}/month  ({note})", (v, b.get_y() + b.get_height() / 2),
                    xytext=(4, 0), textcoords="offset points", va="center", fontsize=8)
    ax.set_xlim(0, max(vals) * 1.45)
    ax.invert_yaxis()
    ax.set_xlabel("$ per month (730 h), EKS control plane included")
    ax.set_title("10-node cluster, three purchasing options", loc="left")
    ax.grid(axis="y", visible=False)
    _footer(fig, "PROJECTION: not run. Spot and On-Demand prices MEASURED on 2026-12-04 (make costs); configuration hypothetical.")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(out / "a5-projection-10-nodes.png")
    plt.close(fig)


def plot_t6(hpa, panels, t6, day, out, plt, mdates):
    """T6: HPA CPU signal, replicas and Karpenter nodes on a shared time axis (one y-scale per panel)."""
    lo = at(day, t6["start"]) - dt.timedelta(minutes=3)
    hi = at(day, t6["end"]) + dt.timedelta(minutes=1)
    load = (at(day, t6["start"]), at(day, t6["load_off"]))

    def clip(series):
        pts = [(t, v) for t, v in zip(series["times"], series["values"]) if lo <= t <= hi]
        return [t for t, _ in pts], [v for _, v in pts]

    fig, axes = plt.subplots(3, 1, figsize=(7.5, 6.6), sharex=True, gridspec_kw={"hspace": 0.45})
    a1, a2, a3 = axes
    a1.plot(*clip(hpa["hpa_cpu_utilization"]), color=BLUE, label="HPA CPU utilization")
    a1.axhline(t6["target_pct"], color=INK2, linewidth=0.8, linestyle=(0, (4, 2)))
    a1.annotate(f"target {t6['target_pct']} %", (hi, t6["target_pct"]), xytext=(-2, 3), textcoords="offset points",
                ha="right", fontsize=7, color=INK2)
    a1.set_title("CPU signal seen by the HPA", loc="left", pad=24)
    a1.set_ylabel("% of CPU request")
    a2.step(*clip(hpa["hpa_desired_replicas"]), where="post", color=INK, label="HPA desired replicas")
    a2.step(*clip(hpa["pods_running_spot_demo"]), where="post", color=AQUA, label="spot-demo pods Running")
    a2.step(*clip(hpa["pods_pending"]), where="post", color=YELLOW, label="Pending pods (demo)")
    a2.set_title("Replicas: max 12, NodePool CPU limits cap what can run", loc="left")
    a2.set_ylabel("pods")
    nodes = next(p for p in panels if p["title"] == "Karpenter nodes by capacity type")
    for name, color in (("spot", BLUE), ("on-demand", ORANGE)):
        s = next((x for x in nodes["series"] if x["name"] == name), None)
        if s:
            a3.step(*clip(s), where="post", color=color, label=f"{name} nodes")
    a3.set_title("Karpenter nodes by capacity type", loc="left")
    a3.set_ylabel("nodes")
    for ax in axes:
        ax.axvspan(*load, color="#f2f2f2", zorder=0)
        ax.set_ylim(bottom=0)
        ax.set_xlim(lo, hi)
        for i, (name, hhmmss) in enumerate(t6["events"]):
            x = at(day, hhmmss)
            ax.axvline(x, color="#9e9e9e", linewidth=0.7, linestyle=(0, (3, 3)), zorder=1)
            if ax is a1:  # above the plot area, alternating rows so close events do not collide
                ax.annotate(name, (x, 1.0), xycoords=("data", "axes fraction"), xytext=(0, 2 + 9 * (i % 2)),
                            textcoords="offset points", fontsize=6.5, color=INK2, va="bottom", ha="center")
        ax.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.0, 1.0), handlelength=1.5)
    a3.yaxis.get_major_locator().set_params(integer=True)
    a2.yaxis.get_major_locator().set_params(integer=True)
    _timeaxis(a3, mdates)
    _footer(fig, "MEASURED: kube-state-metrics / HPA status and dashboard node counts (Prometheus, 15 s step). Grey band:"
                 " load generator on (4 clients).")
    fig.subplots_adjust(left=0.09, right=0.76, top=0.93, bottom=0.09)
    fig.savefig(out / "a6-t6-autoscaling.png")
    plt.close(fig)


# ------------------------------------------------------------------ main
def load_session(data):
    """meta.json + probe log + interruption milestones + dashboard series of one session directory."""
    meta = json.loads((data / "meta.json").read_text(encoding="utf-8"))
    day = dt.date.fromisoformat(meta["day"])
    records = parse_prober((data / meta["prober"]).read_text(encoding="utf-8").splitlines(), day)
    rows = read_csv(data / "interruptions.csv")
    panels = load_prometheus(data / meta["prometheus"])
    metrics = []
    for row in rows:
        m = interruption_metrics(row, day, records)
        t0 = at(day, row["t0"])
        m["min_pods_available"], m["seconds_below_desired_15s"] = pods_below_desired(
            panels, t0, t0 + dt.timedelta(seconds=WINDOW_S))
        metrics.append(m)
    return meta, day, records, rows, panels, metrics


def write_rows(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator=LF)
        w.writeheader()
        w.writerows(rows)


def _pyplot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    _style(plt)
    return plt, mdates


def run_session(data, out):
    meta, day, records, rows, panels, metrics = load_session(data)
    figures = meta["figures"]
    derived = data / "derived"
    write_rows(derived / "interruption-comparison.csv", metrics)

    cost = None
    if meta.get("cost_at"):
        cost_panel = {p["title"]: p for p in panels}
        when = at(day, meta["cost_at"])  # steady state: 2 Spot application nodes, no fallback node
        app_spot = value_at(cost_panel["Karpenter node cost ($/h)"]["series"][0], when)
        app_od = value_at(cost_panel["Same capacity at On-Demand price ($/h)"]["series"][0], when)
        cost = cost_breakdown(app_spot, app_od, read_csv(data / "list-prices.csv"))
        with open(derived / "cost-breakdown.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator=LF)
            w.writerow(["item", "spot_design_usd_h", "all_on_demand_usd_h", "data_class"])
            for k, v in cost["fixed"].items():
                w.writerow([k, f"{v:.4f}", f"{v:.4f}", "CALCULATED (list price)"])
            w.writerow(["Application nodes (2 x .large)", f"{cost['app_spot_h']:.4f}", f"{cost['app_od_h']:.4f}",
                        f"MEASURED (Karpenter price estimates, {meta['cost_at']} UTC)"])
            w.writerow(["Total", f"{cost['total_spot_h']:.4f}", f"{cost['total_od_h']:.4f}", "CALCULATED"])
            w.writerow(["Saving on application nodes (%)", f"{cost['app_saving_pct']:.1f}", "", "CALCULATED from MEASURED"])
            w.writerow(["Saving on the whole cluster (%)", f"{cost['total_saving_pct']:.1f}", "", "CALCULATED"])

    t6 = meta.get("t6")
    hpa = None
    if t6:
        hpa = load_hpa(data / t6["hpa"])
        summary = t6_summary(hpa, panels, records, at(day, t6["start"]), at(day, t6["end"]))
        write_rows(derived / "t6-summary.csv", [{"window": f'{t6["start"]}-{t6["end"]}', **summary}])
        print("T6:", summary)

    plt, mdates = _pyplot()
    (out / "dashboard").mkdir(parents=True, exist_ok=True)
    if "dashboard" in figures:
        plot_dashboard(panels, meta, day, out, plt, mdates)
    if "a1" in figures:
        plot_availability(metrics, out, plt)
    if "a2" in figures:
        plot_milestones(metrics, out, plt)
    if "a3" in figures:
        plot_traffic(rows, records, day, out, plt)
    if "a4" in figures and cost:
        plot_costs(cost, out, plt)
    if "a0" in figures:
        plot_prices(read_csv(data / meta["prices"]), out, plt)
    if "a5" in figures:
        plot_projection(read_csv(data / meta["projection"]), out, plt)
    if "a6" in figures and hpa:
        plot_t6(hpa, panels, t6, day, out, plt, mdates)
    print(f"{meta['session']}: figures {', '.join(figures)} written to {out}")
    for m in metrics:
        print(m)
    if cost:
        print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in cost.items() if k != "fixed"})


def load_windows(d, meta):
    """Control-plane window of one session from its eksctl logs (meta["eksctl"])."""
    read = lambda key: (d / meta["eksctl"][key]).read_text(encoding="utf-8").splitlines()  # noqa: E731
    return control_plane_window(read("create"), read("delete"))


def run_campaign(dirs, out, derived, billing=None):
    """Every interruption run of every session on the same 300 s window: availability and milestones.
    With a billing directory: calculated vs AWS-reported cost per session (figure c3)."""
    metrics, windows = [], {}
    for d in dirs:
        meta = load_session(d)
        for m in meta[5]:
            metrics.append({"session": meta[0]["session"], **m})
        if "eksctl" in meta[0]:
            windows[meta[0]["session"]] = load_windows(d, meta[0])
    order = {"T2": 0, "T3": 1, "R1": 2, "T4": 3}  # notice-based runs first, the no-notice baseline last
    metrics.sort(key=lambda m: (order.get(m["test"].split()[0], 9), m["test"]))
    write_rows(derived / "interruption-comparison.csv", metrics)
    write_rows(derived / "t2-repeatability.csv", campaign_t2(metrics))
    plt, mdates = _pyplot()
    out.mkdir(parents=True, exist_ok=True)
    plot_availability(metrics, out, plt, name="c1-availability-all-interruptions.png",
                      footer=" R1 = genuine AWS reclaim during T6.")
    plot_milestones(metrics, out, plt, name="c2-milestones-all-interruptions.png",
                    footer=MILESTONE_FOOTER + LF + "R1 (genuine AWS reclaim): t0 = EC2 notice (Spot request status time).")
    print(f"{len(metrics)} interruption runs from {len(dirs)} sessions written to {out} and {derived}")
    for r in campaign_t2(metrics):
        print(r)
    if billing and billing.is_dir():
        recon = reconcile_costs(read_csv(billing / "calculated-costs.csv"),
                                billing_by_day(read_csv(billing / "cost-explorer-daily-by-service.csv", "utf-8-sig")), windows)
        write_rows(derived / "cost-reconciliation.csv", recon)
        plot_billing(recon, read_csv(billing / "credits.csv"), out, plt)
        for r in recon:
            print(r)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default="docs/data/s1", help="session directory (with meta.json)")
    ap.add_argument("--out", help="figure directory (default: docs/figures/<session dir> or docs/figures/campaign)")
    ap.add_argument("--campaign", nargs="+", metavar="DATA_DIR", help="compare the interruption runs of several sessions")
    ap.add_argument("--derived", default="docs/data/campaign", help="campaign tables directory")
    ap.add_argument("--billing", default="docs/data/campaign/billing",
                    help="Cost Explorer export + calculated costs (campaign mode; skipped if missing)")
    args = ap.parse_args()
    if args.campaign:
        run_campaign([Path(d) for d in args.campaign], Path(args.out or "docs/figures/campaign"), Path(args.derived),
                     Path(args.billing))
    else:
        data = Path(args.data)
        run_session(data, Path(args.out or Path("docs/figures") / data.name))


if __name__ == "__main__":
    main()
