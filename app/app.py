#!/usr/bin/env python3
"""spot-demo: a small demo web application (Python standard library only).

Every response tells which pod answered and which node it runs on
(Spot or On-Demand, instance type, availability zone, Karpenter NodePool).

Endpoints:
  /         one line of text (or an HTML page when the client asks for HTML)
  /healthz  liveness: the process is alive
  /readyz   readiness: 503 while draining (the pod leaves the Service)
  /burn?ms= burns CPU for `ms` milliseconds (autoscaling tests, capped at 2000)
  /metrics  Prometheus metrics
"""
import html
import json
import os
import signal
import ssl
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PORT = int(os.environ.get("PORT", "8080"))
POD_NAME = os.environ.get("POD_NAME", "local")
NODE_NAME = os.environ.get("NODE_NAME", "")
DRAIN_SECONDS = float(os.environ.get("DRAIN_SECONDS", "3"))
MAX_BURN_MS = 2000
SA_DIR = "/var/run/secrets/kubernetes.io/serviceaccount"
KNOWN_PATHS = {"/", "/healthz", "/readyz", "/burn", "/metrics"}

STATE = {"ready": True, "started": time.time()}
LOCK = threading.Lock()
REQUESTS = {}  # (path, HTTP status) -> number of requests


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} [{POD_NAME}] {msg}", flush=True)


def fetch_node_labels(node_name):
    """Read this node's labels from the Kubernetes API (the ServiceAccount may 'get nodes')."""
    host = os.environ.get("KUBERNETES_SERVICE_HOST")
    if not node_name or not host:
        return {}
    port = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
    try:
        with open(f"{SA_DIR}/token", encoding="utf-8") as f:
            token = f.read().strip()
        ctx = ssl.create_default_context(cafile=f"{SA_DIR}/ca.crt")
        req = urllib.request.Request(
            f"https://{host}:{port}/api/v1/nodes/{node_name}",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(req, context=ctx, timeout=5) as resp:
            return json.load(resp).get("metadata", {}).get("labels", {})
    except Exception as exc:  # the app stays usable without this information
        log(f"node labels unavailable: {exc}")
        return {}


def describe_node(labels, node_name=NODE_NAME):
    """Map node labels (Karpenter or EKS managed node group) to a small, display-friendly dict."""
    capacity = labels.get("karpenter.sh/capacity-type") or labels.get("eks.amazonaws.com/capacityType", "unknown")
    return {
        "node": node_name or "local",
        "capacity_type": capacity.lower().replace("_", "-"),  # SPOT -> spot, ON_DEMAND -> on-demand
        "instance_type": labels.get("node.kubernetes.io/instance-type", "unknown"),
        "zone": labels.get("topology.kubernetes.io/zone", "unknown"),
        "nodepool": labels.get("karpenter.sh/nodepool") or labels.get("eks.amazonaws.com/nodegroup", "-"),
    }


NODE = describe_node(fetch_node_labels(NODE_NAME))


def summary_line():
    return (f"pod={POD_NAME} node={NODE['node']} capacity={NODE['capacity_type']} "
            f"type={NODE['instance_type']} zone={NODE['zone']} nodepool={NODE['nodepool']}")


def burn_cpu(ms):
    end = time.perf_counter() + ms / 1000.0
    n = 0
    while time.perf_counter() < end:
        n += 1
    return n


def render_metrics():
    labels = (f'capacity_type="{NODE["capacity_type"]}",instance_type="{NODE["instance_type"]}",'
              f'zone="{NODE["zone"]}",nodepool="{NODE["nodepool"]}"')
    with LOCK:
        items = sorted(REQUESTS.items())
    lines = ["# HELP spotdemo_requests_total HTTP requests served by this pod.",
             "# TYPE spotdemo_requests_total counter"]
    for (path, code), count in items:
        lines.append(f'spotdemo_requests_total{{path="{path}",code="{code}",{labels}}} {count}')
    lines += [
        "# HELP spotdemo_info Information about the node hosting this pod.",
        "# TYPE spotdemo_info gauge",
        f"spotdemo_info{{{labels}}} 1",
        "# HELP spotdemo_ready 1 when the pod accepts traffic, 0 while draining.",
        "# TYPE spotdemo_ready gauge",
        f"spotdemo_ready {1 if STATE['ready'] else 0}",
        "# HELP spotdemo_uptime_seconds Pod uptime in seconds.",
        "# TYPE spotdemo_uptime_seconds gauge",
        f"spotdemo_uptime_seconds {time.time() - STATE['started']:.0f}",
    ]
    return "\n".join(lines) + "\n"


def render_html():
    color = "#1f9d55" if NODE["capacity_type"] == "spot" else "#2b6cb0"
    rows = "".join(f"<tr><th>{html.escape(k)}</th><td>{html.escape(str(v))}</td></tr>" for k, v in
                   [("Pod", POD_NAME), ("Node", NODE["node"]), ("Instance type", NODE["instance_type"]),
                    ("Zone", NODE["zone"]), ("NodePool", NODE["nodepool"])])
    badge = html.escape(NODE["capacity_type"].upper())
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="2"><title>spot-demo</title>
<style>body{{font-family:system-ui,sans-serif;margin:3rem;color:#1a202c}}
.badge{{display:inline-block;padding:.6rem 1.2rem;border-radius:.5rem;color:#fff;background:{color};font-size:2rem}}
table{{margin-top:1.5rem;border-collapse:collapse}}th,td{{text-align:left;padding:.4rem 1rem;border-bottom:1px solid #e2e8f0}}</style>
</head><body><h1>SpotGuard — Kubernetes on EC2 Spot</h1>
<div class="badge">{badge}</div><table>{rows}</table></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "spot-demo/1.0"

    def _send(self, code, body, ctype="text/plain; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        path = urlparse(self.path).path
        with LOCK:
            key = (path if path in KNOWN_PATHS else "other", code)
            REQUESTS[key] = REQUESTS.get(key, 0) + 1

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/healthz":
            return self._send(200, "ok\n")
        if url.path == "/readyz":
            return self._send(200, "ready\n") if STATE["ready"] else self._send(503, "draining\n")
        if url.path == "/metrics":
            return self._send(200, render_metrics(), "text/plain; version=0.0.4; charset=utf-8")
        if url.path == "/burn":
            try:
                ms = max(0, min(int(parse_qs(url.query).get("ms", ["100"])[0]), MAX_BURN_MS))
            except ValueError:
                return self._send(400, "invalid ms parameter\n")
            burn_cpu(ms)
            return self._send(200, f"burn={ms}ms {summary_line()}\n")
        if url.path == "/":
            if "text/html" in self.headers.get("Accept", ""):
                return self._send(200, render_html(), "text/html; charset=utf-8")
            return self._send(200, summary_line() + "\n")
        return self._send(404, "not found\n")

    def log_message(self, fmt, *args):  # no per-request access log (too verbose)
        pass


def start_draining(server, drain_seconds=DRAIN_SECONDS):
    """Graceful shutdown: report not-ready at once, keep serving, stop after `drain_seconds`.

    Returns False if a drain is already in progress (signals are idempotent).
    """
    with LOCK:
        if not STATE["ready"]:
            return False
        STATE["ready"] = False
    log(f"draining: readiness=503, stopping in {drain_seconds:g}s")

    def stop():
        time.sleep(drain_seconds)
        server.shutdown()

    threading.Thread(target=stop, daemon=True).start()
    return True


def main():
    server = ThreadingHTTPServer((os.environ.get("BIND_ADDRESS", "0.0.0.0"), PORT), Handler)
    server.daemon_threads = True

    def on_signal(signum, _frame):
        log(f"signal {signum} received")
        start_draining(server)

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    log(f"listening on port {PORT} — {summary_line()}")
    server.serve_forever()
    server.server_close()
    log("clean shutdown complete")


if __name__ == "__main__":
    main()
