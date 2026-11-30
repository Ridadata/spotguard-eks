#!/usr/bin/env python3
"""spot-demo : petite application web de démonstration (bibliothèque standard Python uniquement).

Chaque réponse indique quel pod a répondu et sur quel nœud il tourne
(Spot ou On-Demand, type d'instance, zone, NodePool).

Points d'entrée :
  /         une ligne de texte (ou une page HTML si le navigateur demande du HTML)
  /healthz  liveness : le processus répond
  /readyz   readiness : 503 pendant l'arrêt gracieux (le pod sort du Service)
  /burn?ms= consomme du CPU pendant ms millisecondes (tests d'autoscaling, max 2000)
  /metrics  métriques au format Prometheus
"""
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
SA_DIR = "/var/run/secrets/kubernetes.io/serviceaccount"
KNOWN_PATHS = {"/", "/healthz", "/readyz", "/burn", "/metrics"}

STATE = {"ready": True, "started": time.time()}
LOCK = threading.Lock()
REQUESTS = {}  # (chemin, code HTTP) -> nombre de requêtes


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} [{POD_NAME}] {msg}", flush=True)


def fetch_node_labels(node_name):
    """Lit les labels du nœud via l'API Kubernetes (le ServiceAccount a le droit 'get nodes')."""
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
    except Exception as exc:  # l'application reste utilisable sans ces informations
        log(f"labels du nœud indisponibles : {exc}")
        return {}


def describe_node(labels):
    capacity = labels.get("karpenter.sh/capacity-type") or labels.get("eks.amazonaws.com/capacityType", "inconnu")
    return {
        "node": NODE_NAME or "local",
        "capacity_type": capacity.lower().replace("_", "-"),  # SPOT -> spot, ON_DEMAND -> on-demand
        "instance_type": labels.get("node.kubernetes.io/instance-type", "inconnu"),
        "zone": labels.get("topology.kubernetes.io/zone", "inconnue"),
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
    lines = ["# HELP spotdemo_requests_total Requetes HTTP servies par ce pod.",
             "# TYPE spotdemo_requests_total counter"]
    for (path, code), count in items:
        lines.append(f'spotdemo_requests_total{{path="{path}",code="{code}",{labels}}} {count}')
    lines += [
        "# HELP spotdemo_info Informations sur le noeud qui heberge ce pod.",
        "# TYPE spotdemo_info gauge",
        f"spotdemo_info{{{labels}}} 1",
        "# HELP spotdemo_ready 1 si le pod accepte du trafic, 0 pendant l'arret gracieux.",
        "# TYPE spotdemo_ready gauge",
        f"spotdemo_ready {1 if STATE['ready'] else 0}",
        "# HELP spotdemo_uptime_seconds Duree de vie du pod en secondes.",
        "# TYPE spotdemo_uptime_seconds gauge",
        f"spotdemo_uptime_seconds {time.time() - STATE['started']:.0f}",
    ]
    return "\n".join(lines) + "\n"


def render_html():
    color = "#1f9d55" if NODE["capacity_type"] == "spot" else "#2b6cb0"
    rows = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in
                   [("Pod", POD_NAME), ("Nœud", NODE["node"]), ("Type d'instance", NODE["instance_type"]),
                    ("Zone", NODE["zone"]), ("NodePool", NODE["nodepool"])])
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="2"><title>spot-demo</title>
<style>body{{font-family:system-ui,sans-serif;margin:3rem;color:#1a202c}}
.badge{{display:inline-block;padding:.6rem 1.2rem;border-radius:.5rem;color:#fff;background:{color};font-size:2rem}}
table{{margin-top:1.5rem;border-collapse:collapse}}th,td{{text-align:left;padding:.4rem 1rem;border-bottom:1px solid #e2e8f0}}</style>
</head><body><h1>Kubernetes sur EC2 Spot — ENSAH</h1>
<div class="badge">{NODE["capacity_type"].upper()}</div><table>{rows}</table></body></html>"""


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
            key = (path if path in KNOWN_PATHS else "autre", code)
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
                ms = max(0, min(int(parse_qs(url.query).get("ms", ["100"])[0]), 2000))
            except ValueError:
                return self._send(400, "parametre ms invalide\n")
            burn_cpu(ms)
            return self._send(200, f"burn={ms}ms {summary_line()}\n")
        if url.path == "/":
            if "text/html" in self.headers.get("Accept", ""):
                return self._send(200, render_html(), "text/html; charset=utf-8")
            return self._send(200, summary_line() + "\n")
        return self._send(404, "not found\n")

    def log_message(self, fmt, *args):  # pas de journal par requête (trop verbeux)
        pass


def main():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True

    def on_signal(signum, _frame):
        if not STATE["ready"]:
            return
        log(f"signal {signum} reçu : readiness=503 puis arrêt dans {DRAIN_SECONDS:.0f}s")
        STATE["ready"] = False

        def stop():
            time.sleep(DRAIN_SECONDS)
            server.shutdown()

        threading.Thread(target=stop, daemon=True).start()

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    log(f"démarrage sur le port {PORT} — {summary_line()}")
    server.serve_forever()
    server.server_close()
    log("arrêt propre terminé")


if __name__ == "__main__":
    main()
