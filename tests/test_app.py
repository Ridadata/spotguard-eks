"""Unit tests for app/app.py: HTTP endpoints, metrics, node description and graceful draining."""
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from _helpers import load_module

app = load_module("spotdemo_app", "app/app.py")


def start_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


class EndpointTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.thread = start_server()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        app.STATE["ready"] = True

    def tearDown(self):
        app.STATE["ready"] = True

    def get(self, path, headers=None):
        req = urllib.request.Request(self.base + path, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read().decode(), resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode(), err.headers.get("Content-Type", "")

    def test_root_returns_summary_line(self):
        status, body, ctype = self.get("/")
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith("pod="))
        for field in ("node=", "capacity=", "type=", "zone=", "nodepool="):
            self.assertIn(field, body)
        self.assertIn("text/plain", ctype)

    def test_root_returns_html_for_browsers(self):
        status, body, ctype = self.get("/", {"Accept": "text/html"})
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn("<!doctype html>", body)
        self.assertIn("Kubernetes on EC2 Spot", body)

    def test_healthz(self):
        self.assertEqual(self.get("/healthz")[:2], (200, "ok\n"))

    def test_readyz_flips_to_503_while_draining_but_liveness_stays_ok(self):
        self.assertEqual(self.get("/readyz")[:2], (200, "ready\n"))
        app.STATE["ready"] = False
        self.assertEqual(self.get("/readyz")[:2], (503, "draining\n"))
        self.assertEqual(self.get("/healthz")[0], 200)
        self.assertEqual(self.get("/")[0], 200)  # still serves traffic during the drain

    def test_burn_validates_and_caps_the_duration(self):
        self.assertIn("burn=5ms", self.get("/burn?ms=5")[1])
        self.assertIn("burn=0ms", self.get("/burn?ms=-3")[1])
        self.assertEqual(self.get("/burn?ms=abc")[0], 400)
        original = app.MAX_BURN_MS
        try:
            app.MAX_BURN_MS = 20
            self.assertIn("burn=20ms", self.get("/burn?ms=999999")[1])
        finally:
            app.MAX_BURN_MS = original

    def test_unknown_path_is_404_and_counted_as_other(self):
        self.assertEqual(self.get("/does-not-exist")[0], 404)
        metrics = self.get("/metrics")[1]
        self.assertIn('path="other",code="404"', metrics)

    def test_metrics_exposition_format(self):
        status, body, ctype = self.get("/metrics")
        self.assertEqual(status, 200)
        self.assertIn("version=0.0.4", ctype)
        for line in body.strip().splitlines():
            self.assertTrue(line.startswith(("# HELP ", "# TYPE ", "spotdemo_")), line)
        self.assertIn("spotdemo_ready 1", body)
        self.assertIn("# TYPE spotdemo_requests_total counter", body)


class DescribeNodeTest(unittest.TestCase):
    def test_karpenter_spot_node(self):
        node = app.describe_node({
            "karpenter.sh/capacity-type": "spot",
            "node.kubernetes.io/instance-type": "c6i.large",
            "topology.kubernetes.io/zone": "us-east-1b",
            "karpenter.sh/nodepool": "spot",
        }, node_name="ip-10-0-0-1")
        self.assertEqual(node, {"node": "ip-10-0-0-1", "capacity_type": "spot", "instance_type": "c6i.large",
                                "zone": "us-east-1b", "nodepool": "spot"})

    def test_eks_managed_node_group_labels_are_normalised(self):
        node = app.describe_node({"eks.amazonaws.com/capacityType": "ON_DEMAND",
                                  "eks.amazonaws.com/nodegroup": "system-od"}, node_name="n1")
        self.assertEqual(node["capacity_type"], "on-demand")
        self.assertEqual(node["nodepool"], "system-od")

    def test_no_labels(self):
        node = app.describe_node({}, node_name="")
        self.assertEqual(node, {"node": "local", "capacity_type": "unknown", "instance_type": "unknown",
                                "zone": "unknown", "nodepool": "-"})


class DrainTest(unittest.TestCase):
    def tearDown(self):
        app.STATE["ready"] = True

    def test_start_draining_stops_the_server_once(self):
        server, thread = start_server()
        try:
            self.assertTrue(app.start_draining(server, drain_seconds=0.05))
            self.assertFalse(app.STATE["ready"])
            self.assertFalse(app.start_draining(server, drain_seconds=0.05))  # idempotent
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive(), "server did not stop after the drain delay")
        finally:
            server.server_close()


if __name__ == "__main__":
    unittest.main()
