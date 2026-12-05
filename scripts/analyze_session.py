#!/usr/bin/env python3
"""Offline analysis of a SpotGuard test session: no AWS call, no cluster needed.

Rebuilds the 12 Grafana dashboard panels from the exported Prometheus time series and draws the comparison
charts of the report, from the committed, ID-free dataset (docs/data/<session>/).

Usage:
    python3 scripts/analyze_session.py [--data docs/data/s1] [--out docs/figures/s1] [--day 2026-12-05]

Every figure and table states its data class:
    MEASURED    taken as-is from the session exports (Prometheus series, probe log, Karpenter timestamps)
    CALCULATED  derived from measured data (durations, fixed-window availability) or from public list prices
    PROJECTION  a hypothetical configuration (10-node cluster), not something that ran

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

# Test markers drawn on the dashboard charts (UTC), as triggered in Session 1.
MARKERS = [("T1", "11:51:13"), ("T2.1", "11:54:38"), ("T2.2", "12:01:48"), ("T3", "12:09:05"),
           ("T4", "12:17:02"), ("T5", "12:23:27"), ("", "12:24:49")]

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


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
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
        "detection_s": secs("t0", "t1"), "notice_to_ready_s": secs("notice", "t2") if t["notice"] else None,
        "replacement_ready_s": secs("t0", "t2"), "pods_restored_s": secs("t0", "t3"),
        "old_node_gone_s": secs("t0", "t4"),
        "notice_to_old_node_gone_s": secs("notice", "t4") if t["notice"] else None,
        "replacement": f'{row["replacement_type"]} {row["replacement_capacity"]}',
        "window_requests": req, "window_failures": fails,
        "window_availability_pct": None if pct is None else round(pct, 2),
        # As printed by availability-report.sh during the session (MEASURED; window t0 -> report time).
        "reported_requests": int(row["report_requests"]), "reported_failures": int(row["report_failures"]),
        "reported_availability_pct": float(row["report_availability_pct"]),
    }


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


def value_at(series, when):
    """Value of the series sample closest to `when` (None for an empty series)."""
    if not series["times"]:
        return None
    i = min(range(len(series["times"])), key=lambda k: abs((series["times"][k] - when).total_seconds()))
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
def _style(plt):
    plt.rcParams.update({
        "figure.dpi": 100, "savefig.dpi": 300, "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold",
        "axes.edgecolor": "#bdbdbd", "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
        "axes.spines.right": False, "legend.frameon": False, "text.color": INK, "lines.linewidth": 1.8,
    })


def _markers(ax, day, label=True):
    for name, hhmmss in MARKERS:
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


def plot_dashboard(panels, day, out, plt, mdates):
    """One figure per Grafana panel + an overview grid. Stat panels are drawn over time with their last value."""
    colors = {"spot": BLUE, "on-demand": ORANGE}
    order = [BLUE, ORANGE, AQUA, YELLOW]
    names = []
    for idx, p in enumerate(panels, start=1):
        fig, ax = plt.subplots(figsize=(7.5, 2.8))
        _draw_panel(ax, p, colors, order, mdates, day)
        _footer(fig, "MEASURED: Prometheus export of the SpotGuard dashboard query, 15 s step, Session 1 (2026-12-05)."
                " Dashed lines: test triggers.")
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        name = f"d{idx:02d}-{re.sub(r'[^a-z0-9]+', '-', p['title'].lower()).strip('-')[:40]}.png"
        fig.savefig(out / "dashboard" / name)
        plt.close(fig)
        names.append(name)
    fig, axes = plt.subplots(6, 2, figsize=(11, 16.5), gridspec_kw={"hspace": 0.75, "wspace": 0.18})
    for ax, p in zip(axes.flat, panels):
        _draw_panel(ax, p, colors, order, mdates, day, compact=True)
    fig.suptitle("SpotGuard dashboard rebuilt from the measured Prometheus series (Session 1, 2026-12-05)",
                 fontsize=12, fontweight="bold")
    _footer(fig, "MEASURED: 12 dashboard queries exported from Prometheus (15 s step), time in UTC. Dashed lines: T1, T2.1,"
                 " T2.2, T3, T4, T5 (inflate 1, then 0).")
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


def _draw_panel(ax, p, colors, order, mdates, day, compact=False):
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
    _markers(ax, day, label=not compact)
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


def plot_availability(metrics, out, plt):
    """Failed requests (bars from zero) and availability (dot plot) per interruption test, fixed 300 s window."""
    labels = [m["test"] for m in metrics]
    fails = [m["window_failures"] for m in metrics]
    avail = [m["window_availability_pct"] for m in metrics]
    notice = [m["message_kind"] != "instance_terminated" for m in metrics]
    colors = [BLUE if n else ORANGE for n in notice]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.5, 2.9), gridspec_kw={"width_ratios": [1, 1.3]})
    bars = a1.bar(labels, fails, color=colors, width=0.55)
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
    fig.legend(handles=[Patch(color=BLUE, label="2-minute notice used by Karpenter (T2 SQS, T3 FIS)"),
                        Patch(color=ORANGE, label="no notice (T4 terminate)")],
               loc="upper center", ncol=2, fontsize=7.5, bbox_to_anchor=(0.5, 1.0))
    _footer(fig, "CALCULATED from the MEASURED probe log (about 2 requests/s): every test counted over the same 300 s window after t0.")
    fig.tight_layout(rect=(0, 0.05, 1, 0.92))
    fig.savefig(out / "a1-availability-t2-t3-t4.png")
    plt.close(fig)


def plot_milestones(metrics, out, plt):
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
        if m["notice_to_old_node_gone_s"] is not None and m["test"] == "T3":
            deadline = m["detection_s"] + 120
            ax.plot([deadline, deadline], [y - 0.35, y + 0.35], color=CRITICAL, linewidth=1.6)
            ax.annotate("EC2 reclaim\n(notice + 120 s)", (deadline, y + 0.35), xytext=(3, -2),
                        textcoords="offset points", fontsize=6.5, color=INK2, va="top")
    ax.set_yticks(range(len(rows)), [f"{m['test']}\n({m['message_kind']})" for m in rows], fontsize=8)
    ax.set_xlabel("seconds after t0 (trigger)")
    ax.set_title("Interruption handling milestones", loc="left")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, 160)
    ax.legend(fontsize=7, loc="upper left", ncol=2, bbox_to_anchor=(0, -0.2))
    _footer(fig, "MEASURED timestamps (Karpenter logs, watch logs); durations CALCULATED. T3: t0 = FIS start, the notice reached Karpenter at +25 s.")
    fig.set_size_inches(7.5, 3.6)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out / "a2-interruption-milestones.png")
    plt.close(fig)


def plot_traffic(rows, records, day, out, plt):
    """Requests per 10 s around each t0, by node role (interrupted / surviving / replacement) and failures."""
    fig, axes = plt.subplots(len(rows), 1, figsize=(7.5, 1.9 * len(rows)), sharex=True)
    edges = list(range(-60, WINDOW_S, 10))
    for ax, row in zip(axes, rows):
        t0 = at(day, row["t0"])
        roles = {row["target_node"]: "interrupted node", row["survivor_node"]: "surviving node",
                 row["replacement_node"]: "replacement node"}
        stacks = {k: [0] * len(edges) for k in ("surviving node", "interrupted node", "replacement node", "failed")}
        for r in records:
            off = (r["ts"] - t0).total_seconds()
            if -60 <= off < WINDOW_S:
                i = int((off + 60) // 10)
                key = "failed" if not r["ok"] else roles.get(r["node"], "surviving node")
                stacks[key][i] += 1
        bottom = [0] * len(edges)
        for key, color in (("surviving node", BLUE), ("interrupted node", ORANGE), ("replacement node", AQUA),
                           ("failed", CRITICAL)):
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
    axes[0].legend(fontsize=7, ncol=4, loc="lower left", bbox_to_anchor=(0, 1.18))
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


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default="docs/data/s1")
    ap.add_argument("--out", default="docs/figures/s1")
    ap.add_argument("--day", default="2026-12-05")
    args = ap.parse_args()
    data, out = Path(args.data), Path(args.out)
    day = dt.date.fromisoformat(args.day)

    records = parse_prober((data / "raw" / "prober-S1-full.log").read_text(encoding="utf-8").splitlines(), day)
    rows = read_csv(data / "interruptions.csv")
    panels = load_prometheus(data / "raw" / "prometheus-S1.json")
    metrics = []
    for row in rows:
        m = interruption_metrics(row, day, records)
        t0 = at(day, row["t0"])
        m["min_pods_available"], m["seconds_below_desired_15s"] = pods_below_desired(
            panels, t0, t0 + dt.timedelta(seconds=WINDOW_S))
        metrics.append(m)

    cost_panel = {p["title"]: p for p in panels}
    when = at(day, "12:23:15")  # steady state: 2 Spot application nodes, no fallback node
    app_spot = value_at(cost_panel["Karpenter node cost ($/h)"]["series"][0], when)
    app_od = value_at(cost_panel["Same capacity at On-Demand price ($/h)"]["series"][0], when)
    cost = cost_breakdown(app_spot, app_od, read_csv(data / "list-prices.csv"))

    derived = data / "derived"
    derived.mkdir(exist_ok=True)
    with open(derived / "interruption-comparison.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(metrics[0]), lineterminator=LF)
        w.writeheader()
        w.writerows(metrics)
    with open(derived / "cost-breakdown.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator=LF)
        w.writerow(["item", "spot_design_usd_h", "all_on_demand_usd_h", "data_class"])
        for k, v in cost["fixed"].items():
            w.writerow([k, f"{v:.4f}", f"{v:.4f}", "CALCULATED (list price)"])
        w.writerow(["Application nodes (2 x .large)", f"{cost['app_spot_h']:.4f}", f"{cost['app_od_h']:.4f}",
                    "MEASURED (Karpenter price estimates, 12:23:15 UTC)"])
        w.writerow(["Total", f"{cost['total_spot_h']:.4f}", f"{cost['total_od_h']:.4f}", "CALCULATED"])
        w.writerow(["Saving on application nodes (%)", f"{cost['app_saving_pct']:.1f}", "", "CALCULATED from MEASURED"])
        w.writerow(["Saving on the whole cluster (%)", f"{cost['total_saving_pct']:.1f}", "", "CALCULATED"])

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    _style(plt)
    (out / "dashboard").mkdir(parents=True, exist_ok=True)
    names = plot_dashboard(panels, day, out, plt, mdates)
    plot_availability(metrics, out, plt)
    plot_milestones(metrics, out, plt)
    plot_traffic(rows, records, day, out, plt)
    plot_costs(cost, out, plt)
    plot_projection(read_csv(data / "raw" / "projection.csv"), out, plt)
    print(f"{len(names)} dashboard panels + overview + 5 analysis figures written to {out}")
    for m in metrics:
        print(m)
    print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in cost.items() if k != "fixed"})


if __name__ == "__main__":
    main()
