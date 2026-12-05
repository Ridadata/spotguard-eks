"""scripts/analyze_session.py: parsing, availability windows, milestone durations and the cost split,
plus a regression check that the committed Session 1 dataset still gives the published results."""
import datetime as dt
import unittest

from _helpers import ROOT, load_module

an = load_module("analyze_session", "scripts/analyze_session.py")
DAY = dt.date(2026, 12, 5)
DATA = ROOT / "docs" / "data" / "s1"


class ParsingTest(unittest.TestCase):
    def test_probe_lines(self):
        lines = ["Probe: ~2 req/s to http://spot-demo.demo.svc.cluster.local/",
                 "11:51:39 FAIL",
                 "11:52:08 OK pod=spot-demo-1 node=ip-192-168-24-206.ec2.internal capacity=spot type=c5a.large zone=us-east-1f nodepool=spot"]
        recs = an.parse_prober(lines, DAY)
        self.assertEqual(len(recs), 2)
        self.assertFalse(recs[0]["ok"])
        self.assertEqual(recs[1]["node"], "ip-192-168-24-206")
        self.assertEqual(recs[1]["capacity"], "spot")

    def test_time_parsing_keeps_fractions(self):
        t = an.at(DAY, "11:54:40.7")
        self.assertEqual((t.hour, t.minute, t.second, t.microsecond), (11, 54, 40, 700000))
        self.assertIsNone(an.at(DAY, ""))


class ComputationTest(unittest.TestCase):
    def test_availability_window_is_half_open(self):
        recs = an.parse_prober(["10:00:00 OK node=a", "10:00:01 FAIL", "10:00:02 OK node=a"], DAY)
        req, fails, pct = an.availability(recs, an.at(DAY, "10:00:00"), an.at(DAY, "10:00:02"))
        self.assertEqual((req, fails), (2, 1))
        self.assertAlmostEqual(pct, 50.0)
        self.assertEqual(an.availability(recs, an.at(DAY, "11:00:00"), an.at(DAY, "11:00:01"))[2], None)

    def test_cost_split(self):
        prices = [{"item": "a", "usd_per_hour": "0.1"}, {"item": "b", "usd_per_hour": "0.1"}]
        c = an.cost_breakdown(0.05, 0.15, prices)
        self.assertAlmostEqual(c["app_saving_pct"], 66.666, places=2)
        self.assertAlmostEqual(c["total_saving_pct"], 100 * (1 - 0.25 / 0.35), places=6)


class Session1RegressionTest(unittest.TestCase):
    """The committed dataset must keep producing the values published in docs/RESULTS.md and analysis-s1.md."""

    @classmethod
    def setUpClass(cls):
        cls.records = an.parse_prober((DATA / "raw" / "prober-S1-full.log").read_text(encoding="utf-8").splitlines(), DAY)
        cls.rows = {f'{r["test"]}.{r["run"]}': r for r in an.read_csv(DATA / "interruptions.csv")}

    def test_failures_per_test(self):
        expected = {"T2.1": 0, "T2.2": 0, "T3.1": 0, "T4.1": 1}
        for key, fails in expected.items():
            with self.subTest(test=key):
                m = an.interruption_metrics(self.rows[key], DAY, self.records)
                self.assertEqual(m["window_failures"], fails)

    def test_milestones(self):
        m = an.interruption_metrics(self.rows["T3.1"], DAY, self.records)
        self.assertAlmostEqual(m["notice_to_old_node_gone_s"], 85.7, places=1)
        self.assertLess(m["notice_to_old_node_gone_s"], 120)  # drained before EC2's reclaim

    def test_application_saving(self):
        panels = {p["title"]: p for p in an.load_prometheus(DATA / "raw" / "prometheus-S1.json")}
        when = an.at(DAY, "12:23:15")
        spot = an.value_at(panels["Karpenter node cost ($/h)"]["series"][0], when)
        od = an.value_at(panels["Same capacity at On-Demand price ($/h)"]["series"][0], when)
        self.assertAlmostEqual(100 * (1 - spot / od), 67.6, places=1)


if __name__ == "__main__":
    unittest.main()
