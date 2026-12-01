"""The committed Grafana dashboard must be exactly what monitoring/gen_dashboard.py generates."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _helpers import ROOT


class DashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "dashboard.json"
            subprocess.run([sys.executable, str(ROOT / "monitoring" / "gen_dashboard.py"), str(out)],
                           check=True, capture_output=True)
            cls.generated = json.loads(out.read_text(encoding="utf-8"))

    def test_committed_file_is_up_to_date(self):
        committed = json.loads((ROOT / "monitoring" / "dashboard-spot.json").read_text(encoding="utf-8"))
        self.assertEqual(committed, self.generated,
                         "run: python3 monitoring/gen_dashboard.py monitoring/dashboard-spot.json")

    def test_panels_are_well_formed(self):
        panels = self.generated["panels"]
        self.assertEqual(len(panels), 12)
        self.assertEqual(len({p["id"] for p in panels}), len(panels))
        for panel in panels:
            self.assertEqual(panel["datasource"]["uid"], "${datasource}")
            self.assertTrue(panel["targets"])
            for target in panel["targets"]:
                self.assertTrue(target["expr"].strip())


if __name__ == "__main__":
    unittest.main()
