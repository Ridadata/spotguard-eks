"""scripts/analyze_session.py: parsing, availability windows, milestone durations, the cost split and billing,
plus regression checks that the committed Session 1 and Session 2 datasets still give the published results."""
import datetime as dt
import json
import unittest

from _helpers import ROOT, load_module

an = load_module("analyze_session", "scripts/analyze_session.py")
DAY = dt.date(2026, 12, 5)
DATA = ROOT / "docs" / "data" / "s1"
DATA2 = ROOT / "docs" / "data" / "s2"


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

    def test_value_at_respects_max_gap(self):
        series = {"times": [an.at(DAY, "10:00:00")], "values": [1.0]}
        self.assertEqual(an.value_at(series, an.at(DAY, "10:00:10")), 1.0)
        self.assertIsNone(an.value_at(series, an.at(DAY, "10:05:00"), max_gap_s=15))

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

    def test_price_chart_input(self):
        """Figure a0: every price row is complete and its saving matches the published 57-69 % range."""
        meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
        rows = an.read_csv(DATA / meta["prices"])
        self.assertEqual(len(rows), 10)
        for r in rows:
            with self.subTest(type=r["instance_type"]):
                od, spot = float(r["on_demand_usd_h"]), float(r["spot_avg_usd_h"])
                self.assertAlmostEqual(100 * (1 - spot / od), float(r["saving_avg_pct"]), delta=0.6)
                self.assertTrue(57 <= float(r["saving_avg_pct"]) <= 69)



class Session2RegressionTest(unittest.TestCase):
    """Session 2: T2 run 3, the genuine AWS interruption R1 (during T6) and the T6 autoscaling run."""

    @classmethod
    def setUpClass(cls):
        cls.meta, cls.day, cls.records, cls.rows, cls.panels, metrics = an.load_session(DATA2)
        cls.m = {m["test"]: m for m in metrics}

    def test_t2_run3(self):
        m = self.m["T2 run 3"]
        self.assertEqual((m["window_failures"], m["reported_requests"]), (0, 625))
        self.assertAlmostEqual(m["replacement_ready_s"], 33.1, places=1)
        self.assertFalse(an.real_notice(m))  # simulated message: no EC2 reclaim behind it

    def test_real_interruption(self):
        m = self.m["R1"]
        self.assertTrue(an.real_notice(m))
        self.assertIsNone(m["reported_requests"])  # no report was run in the middle of T6
        self.assertEqual(m["window_failures"], 0)
        self.assertAlmostEqual(m["detection_s"], 3.1, places=1)
        self.assertAlmostEqual(m["replacement_ready_s"], 42.7, places=1)
        self.assertLess(m["old_node_gone_s"], 120)  # drained before EC2's reclaim

    def test_t6_summary(self):
        t6 = self.meta["t6"]
        s = an.t6_summary(an.load_hpa(DATA2 / t6["hpa"]), self.panels, self.records,
                          an.at(self.day, t6["start"]), an.at(self.day, t6["end"]))
        self.assertEqual((s["max_desired_replicas"], s["max_on_demand_nodes"], s["failures"]), (11, 1, 0))
        self.assertGreater(s["requests"], 2500)

    def test_application_saving(self):
        panels = {p["title"]: p for p in self.panels}
        when = an.at(self.day, self.meta["cost_at"])
        spot = an.value_at(panels["Karpenter node cost ($/h)"]["series"][0], when)
        od = an.value_at(panels["Same capacity at On-Demand price ($/h)"]["series"][0], when)
        self.assertAlmostEqual(100 * (1 - spot / od), 68.8, places=1)


class CampaignTest(unittest.TestCase):
    def test_t2_repeatability(self):
        metrics = an.load_session(DATA)[5] + an.load_session(DATA2)[5]
        rows = {r["milestone"]: r for r in an.campaign_t2(metrics)}
        self.assertEqual(rows["replacement_ready_s"]["runs"], 3)
        self.assertAlmostEqual(rows["replacement_ready_s"]["mean"], 38.5, places=1)
        self.assertEqual(rows["pods_restored_s"]["max"], 59.0)


if __name__ == "__main__":
    unittest.main()


class BillingTest(unittest.TestCase):
    """AWS-reported charges (Cost Explorer export, account-level, provisional) vs the published calculated costs."""

    @classmethod
    def setUpClass(cls):
        billing = ROOT / "docs" / "data" / "campaign" / "billing"
        cls.calculated = an.read_csv(billing / "calculated-costs.csv")
        cls.billed = an.billing_by_day(an.read_csv(billing / "cost-explorer-daily-by-service.csv", "utf-8-sig"))
        cls.windows = {}
        for d in (DATA, DATA2):
            meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            cls.windows[meta["session"]] = an.load_windows(d, meta)
        cls.recon = {r["session"]: r for r in an.reconcile_costs(cls.calculated, cls.billed, cls.windows)}

    def test_reported_totals(self):
        self.assertAlmostEqual(self.billed["2026-12-05"]["Total costs"], 0.2472, places=4)
        self.assertAlmostEqual(self.billed["2026-12-06"]["Total costs"], 0.3701, places=4)
        self.assertAlmostEqual(sum(d["Total costs"] for d in self.billed.values()), 0.62, places=2)

    def test_calculated_totals_kept(self):
        totals = [float(r["usd"]) for r in self.calculated if r["service"] == "Total"]
        self.assertEqual(totals, [0.37, 0.37])

    def test_session1_gap_by_service(self):
        r = self.recon["Session 1"]
        self.assertAlmostEqual(r["difference_usd"], -0.1228, places=4)
        self.assertEqual(r["aws_reported_fis_usd"], 0.0)  # no FIS line in the export
        parts = r["fis_difference_usd"] + r["eks_difference_usd"] + r["rest_difference_usd"]
        self.assertAlmostEqual(parts, r["difference_usd"], places=3)

    def test_control_plane_window(self):
        w = self.windows["Session 1"]
        got = [w[k].strftime("%H:%M:%S") for k in ("create_start", "created", "delete_start", "deleted")]
        self.assertEqual(got, ["11:27:54", "11:37:52", "12:44:05", "12:46:39"])

    def test_billed_eks_hours_fit_created_to_deleted(self):
        for session, r in self.recon.items():
            with self.subTest(session=session):
                self.assertLessEqual(r["cp_hours_created_to_delete_start"], r["eks_hours_implied_by_bill"])
                self.assertLessEqual(r["eks_hours_implied_by_bill"], r["cp_hours_created_to_deleted"])
