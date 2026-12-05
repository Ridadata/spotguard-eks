#!/usr/bin/env python3
"""Export the SpotGuard dashboard's time series from Prometheus to JSON, READ-ONLY, before a cluster is deleted.

Usage (repository root, kubectl pointing at the cluster):
    python3 scripts/export_prometheus.py START END [STEP_S] [OUTPUT]
    e.g. python3 scripts/export_prometheus.py 2026-12-05T11:50:00Z 2026-12-05T12:28:00Z 15 results/prometheus-S2.json

Every query of monitoring/dashboard-spot.json goes through the API server's service proxy: no port-forward,
nothing is modified. scripts/analyze_session.py reads the result.
"""
import json
import subprocess
import sys
import urllib.parse

PROXY = "/api/v1/namespaces/monitoring/services/kps-kube-prometheus-stack-prometheus:9090/proxy/api/v1/query_range"


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    start, end = sys.argv[1], sys.argv[2]
    step = sys.argv[3] if len(sys.argv) > 3 else "15"
    output = sys.argv[4] if len(sys.argv) > 4 else "results/prometheus-export.json"
    with open("monitoring/dashboard-spot.json", encoding="utf-8") as f:
        dash = json.load(f)
    out = {"start": start, "end": end, "step_s": int(step), "panels": []}
    for panel in dash["panels"]:
        entry = {"title": panel["title"], "targets": []}
        for target in panel.get("targets", []):
            q = urllib.parse.urlencode({"query": target["expr"], "start": start, "end": end, "step": step})
            raw = subprocess.run(["kubectl", "get", "--raw", f"{PROXY}?{q}"], capture_output=True, text=True)
            if raw.returncode != 0:
                entry["targets"].append({"expr": target["expr"], "error": raw.stderr.strip()[:300]})
                continue
            entry["targets"].append({"expr": target["expr"], "legend": target.get("legendFormat", ""),
                                     "series": json.loads(raw.stdout)["data"]["result"]})
        out["panels"].append(entry)
        print(f"{panel['title']}: {sum(len(t.get('series', [])) for t in entry['targets'])} series")
    with open(output, "w", encoding="utf-8") as f:
        json.dump(out, f)
    print(f"written {output}")


if __name__ == "__main__":
    main()
