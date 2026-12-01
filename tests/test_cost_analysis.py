"""Unit tests for the pure functions of scripts/cost_analysis.py (no AWS call, no boto3 needed)."""
import json
import unittest

from _helpers import load_module

ca = load_module("cost_analysis", "scripts/cost_analysis.py")


class ParseTest(unittest.TestCase):
    def test_parse_overrides(self):
        self.assertEqual(ca.parse_overrides("t3.large=0.0832, m6i.large=0.096"),
                         {"t3.large": 0.0832, "m6i.large": 0.096})
        self.assertEqual(ca.parse_overrides(""), {})
        self.assertEqual(ca.parse_overrides(None), {})

    def test_parse_on_demand_reads_the_first_positive_usd_price(self):
        product = {"terms": {"OnDemand": {"T1": {"priceDimensions": {
            "D0": {"pricePerUnit": {"USD": "0.0000000000"}},
            "D1": {"pricePerUnit": {"USD": "0.0850000000"}}}}}}}
        self.assertAlmostEqual(ca.parse_on_demand([json.dumps(product)]), 0.085)
        self.assertAlmostEqual(ca.parse_on_demand([product]), 0.085)  # already-decoded documents
        self.assertIsNone(ca.parse_on_demand([]))


class RowsAndProjectionTest(unittest.TestCase):
    def setUp(self):
        spot = {"c6i.large": {"us-east-1a": 0.03, "us-east-1b": 0.05}}
        on_demand = {"c6i.large": 0.10}
        self.rows = ca.build_rows(["c6i.large", "m6i.large"], spot, on_demand)

    def test_build_rows(self):
        c6i, m6i = self.rows
        self.assertEqual(c6i["spot_min_usd_h"], 0.03)
        self.assertAlmostEqual(c6i["spot_avg_usd_h"], 0.04)
        self.assertAlmostEqual(c6i["saving_avg_pct"], 60.0)
        self.assertEqual(c6i["zones"], 2)
        self.assertEqual(c6i["cheapest_zone"], "us-east-1a")
        self.assertAlmostEqual(c6i["on_demand_month_usd"], 73.0)
        self.assertAlmostEqual(c6i["spot_month_usd"], 29.2)
        # Unknown prices stay empty instead of crashing
        self.assertIsNone(m6i["on_demand_usd_h"])
        self.assertIsNone(m6i["saving_avg_pct"])
        self.assertEqual(m6i["zones"], 0)

    def test_projection(self):
        proj = ca.projection(self.rows, nodes=10, od_share=0.3)
        self.assertEqual([p["scenario"] for p in proj],
                         ["100% On-Demand", "100% Spot", "Mixed: 3 On-Demand + 7 Spot"])
        self.assertEqual(proj[0]["saving_on_nodes_pct"], 0.0)
        self.assertAlmostEqual(proj[1]["saving_on_nodes_pct"], 60.0)
        # 10 x 0.10 $/h + EKS 0.10 $/h, over 730 h
        self.assertAlmostEqual(proj[0]["cluster_usd_month"], 803.0)

    def test_projection_without_prices_is_empty(self):
        self.assertEqual(ca.projection(ca.build_rows(["x.large"], {}, {}), 10, 0.3), [])

    def test_fmt(self):
        self.assertEqual(ca.fmt(None), "n/a")
        self.assertEqual(ca.fmt(0.12345), "0.1235")


if __name__ == "__main__":
    unittest.main()
