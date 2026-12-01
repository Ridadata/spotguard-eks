#!/usr/bin/env python3
"""Generates monitoring/dashboard-spot.json (Grafana dashboard as code).
Usage: python3 monitoring/gen_dashboard.py monitoring/dashboard-spot.json
"""
import json
import sys

DS = {"type": "prometheus", "uid": "${datasource}"}
KN = 'kube_node_labels{label_karpenter_sh_capacity_type!=""}'
# Hourly cost of the nodes Karpenter launched: Karpenter's price estimate for each
# (instance type, capacity type, zone) offering multiplied by the number of such nodes.
COST_ACTUAL = (
    'sum(\n'
    '  max by (instance_type, capacity_type, zone) (karpenter_cloudprovider_instance_type_offering_price_estimate)\n'
    '  * on (instance_type, capacity_type, zone)\n'
    '  count by (instance_type, capacity_type, zone) (\n'
    '    label_replace(label_replace(label_replace(' + KN + ',\n'
    '      "instance_type", "$1", "label_node_kubernetes_io_instance_type", "(.+)"),\n'
    '      "capacity_type", "$1", "label_karpenter_sh_capacity_type", "(.+)"),\n'
    '      "zone", "$1", "label_topology_kubernetes_io_zone", "(.+)")\n'
    '  )\n'
    ')'
)
# Same nodes priced at the On-Demand rate (the "what if" baseline for the savings figure).
COST_OD = (
    'sum(\n'
    '  max by (instance_type) (karpenter_cloudprovider_instance_type_offering_price_estimate{capacity_type="on-demand"})\n'
    '  * on (instance_type)\n'
    '  count by (instance_type) (\n'
    '    label_replace(' + KN + ', "instance_type", "$1", "label_node_kubernetes_io_instance_type", "(.+)")\n'
    '  )\n'
    ')'
)

panels = []


def add(p):
    p["id"] = len(panels) + 1
    p["datasource"] = DS
    panels.append(p)


def stat(title, expr, x, y, w=4, h=4, unit="none", decimals=None, desc=""):
    fc = {"defaults": {"unit": unit, "color": {"mode": "thresholds"},
                       "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}]}},
          "overrides": []}
    if decimals is not None:
        fc["defaults"]["decimals"] = decimals
    add({"type": "stat", "title": title, "description": desc,
         "gridPos": {"h": h, "w": w, "x": x, "y": y},
         "targets": [{"refId": "A", "expr": expr, "instant": False, "range": True}],
         "fieldConfig": fc,
         "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                     "colorMode": "value", "graphMode": "area", "justifyMode": "auto",
                     "textMode": "auto", "orientation": "auto"}})


def ts(title, targets, x, y, w=12, h=8, unit="none", desc="", stack=False):
    add({"type": "timeseries", "title": title, "description": desc,
         "gridPos": {"h": h, "w": w, "x": x, "y": y},
         "targets": [{"refId": chr(65 + i), "expr": e, "legendFormat": l} for i, (e, l) in enumerate(targets)],
         "fieldConfig": {"defaults": {"unit": unit,
                                      "custom": {"drawStyle": "line", "lineWidth": 2, "fillOpacity": 15,
                                                 "showPoints": "never", "spanNulls": True,
                                                 "stacking": {"mode": "normal" if stack else "none", "group": "A"}}},
                         "overrides": []},
         "options": {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
                     "tooltip": {"mode": "multi", "sort": "desc"}}})


# Row 1: state and cost
stat("Spot nodes", 'count(kube_node_labels{label_karpenter_sh_capacity_type="spot"}) or vector(0)', 0, 0)
stat("On-Demand nodes (Karpenter fallback)",
     'count(kube_node_labels{label_karpenter_sh_capacity_type="on-demand"}) or vector(0)', 4, 0)
stat("System nodes (On-Demand)", 'count(kube_node_labels{label_role="system"}) or vector(0)', 8, 0)
stat("Karpenter node cost ($/h)", COST_ACTUAL, 12, 0, unit="currencyUSD", decimals=4,
     desc="Sum of Karpenter's price estimates for the nodes it launched (Spot + On-Demand fallback).")
stat("Same capacity at On-Demand price ($/h)", COST_OD, 16, 0, unit="currencyUSD", decimals=4,
     desc="What the same instance types would cost at the On-Demand rate.")
stat("Savings (%)", "(1 - (" + COST_ACTUAL + ") / (" + COST_OD + ")) * 100", 20, 0, unit="percent", decimals=1)

# Row 2
ts("Karpenter nodes by capacity type",
   [('count by (label_karpenter_sh_capacity_type) (' + KN + ')', "{{label_karpenter_sh_capacity_type}}")],
   0, 4, stack=True)
ts("Requests/s served, by node capacity type",
   [('sum by (capacity_type) (rate(spotdemo_requests_total{path="/"}[1m]))', "{{capacity_type}}")],
   12, 4, unit="reqps", stack=True)

# Row 3
ts("spot-demo pods available",
   [('sum(kube_deployment_status_replicas_available{namespace="demo",deployment="spot-demo"})', "available"),
    ('sum(kube_deployment_spec_replicas{namespace="demo",deployment="spot-demo"})', "desired"),
    ('sum(kube_pod_status_phase{namespace="demo",phase="Pending"})', "Pending (namespace demo)")], 0, 12)
ts("Interruption messages received by Karpenter (SQS)",
   [('sum by (message_type) (increase(karpenter_interruption_received_messages_total[5m]))', "{{message_type}}")],
   12, 12, desc="spot_interrupted, rebalance_recommendation, instance_terminated, ...")

# Row 4
ts("Nodes disrupted by Karpenter (reason)",
   [('sum by (reason, capacity_type) (increase(karpenter_nodeclaims_disrupted_total[10m]))',
     "{{reason}} / {{capacity_type}}")], 0, 20)
ts("Nodes created / terminated by Karpenter",
   [('sum by (nodepool) (increase(karpenter_nodeclaims_created_total[10m]))', "created — {{nodepool}}"),
    ('sum by (nodepool) (increase(karpenter_nodeclaims_terminated_total[10m]))', "terminated — {{nodepool}}")],
   12, 20)

dash = {
    "title": "SpotGuard — Kubernetes on EC2 Spot",
    "uid": "spotguard",
    "description": "Project 2 — Cloud Computing / DataOps / MLOps (ENSAH 2026-2027)",
    "tags": ["spot", "karpenter", "spotguard"],
    "timezone": "browser",
    "editable": True,
    "schemaVersion": 39,
    "version": 1,
    "refresh": "10s",
    "time": {"from": "now-1h", "to": "now"},
    "templating": {"list": [{"name": "datasource", "label": "Data source", "type": "datasource",
                              "query": "prometheus", "current": {}, "hide": 0, "refresh": 1,
                              "regex": "", "options": []}]},
    "annotations": {"list": []},
    "panels": panels,
}

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: gen_dashboard.py OUTPUT.json")
    with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as f:
        json.dump(dash, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("panels:", len(panels))
