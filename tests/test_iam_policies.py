"""The IAM policies in iam/ must be valid, small enough for IAM, scoped to the project and free of account IDs."""
import json
import re
import unittest

from _helpers import ROOT

IAM_DIR = ROOT / "iam"
MANAGED_POLICY_MAX_CHARS = 6144  # IAM limit for a customer managed policy, whitespace excluded


def cluster_name():
    match = re.search(r'^export CLUSTER_NAME="([^"]+)"', (ROOT / "env.sh").read_text(encoding="utf-8"), re.M)
    return match.group(1)


def load(name):
    return json.loads((IAM_DIR / name).read_text(encoding="utf-8"))


def as_list(value):
    return value if isinstance(value, list) else [value]


class IamPoliciesTest(unittest.TestCase):
    def test_every_policy_is_valid_and_fits_iam_limits(self):
        files = sorted(IAM_DIR.glob("*.json"))
        self.assertTrue(files, "no policy file in iam/")
        for path in files:
            with self.subTest(policy=path.name):
                text = path.read_text(encoding="utf-8")
                policy = json.loads(text)
                self.assertEqual(policy["Version"], "2012-10-17")
                sids = [s["Sid"] for s in policy["Statement"]]
                self.assertEqual(len(sids), len(set(sids)), "duplicate Sid")
                for statement in policy["Statement"]:
                    self.assertIn(statement["Effect"], ("Allow", "Deny"))
                    self.assertTrue(statement["Action"])
                    self.assertTrue(statement["Resource"])
                self.assertLessEqual(len(re.sub(r"\s", "", text)), MANAGED_POLICY_MAX_CHARS)
                self.assertIsNone(re.search(r"\b\d{12}\b", text), "account IDs must never be committed")

    def test_iam_write_access_is_limited_to_project_names(self):
        policy = load("spotguard-operator-policy.json")
        statement = next(s for s in policy["Statement"] if s["Sid"] == "IamProjectRolesPoliciesProfiles")
        name = cluster_name()
        for resource in as_list(statement["Resource"]):
            with self.subTest(resource=resource):
                self.assertNotEqual(resource, "*")
                self.assertTrue(name in resource or "oidc-provider/oidc.eks." in resource, resource)

    def test_project_resources_match_the_cluster_name(self):
        policy = load("spotguard-operator-policy.json")
        by_sid = {s["Sid"]: s for s in policy["Statement"]}
        name = cluster_name()
        self.assertTrue(by_sid["KarpenterInterruptionQueue"]["Resource"].endswith(f":{name}"))
        self.assertIn(f"repository/{name}/", by_sid["AppImageRepository"]["Resource"])
        # Only the Terraform budgets: the console budgets (SpotGuard-*) must stay out of reach
        self.assertTrue(by_sid["TerraformBudgetsOnly"]["Resource"].endswith(f"budget/{name}-tf-*"))

    def test_guardrails_only_deny(self):
        policy = load("spotguard-guardrails-policy.json")
        self.assertTrue(all(s["Effect"] == "Deny" for s in policy["Statement"]))
        region = next(s for s in policy["Statement"] if s["Sid"] == "OnlyUsEast1")
        self.assertEqual(region["Condition"]["StringNotEquals"]["aws:RequestedRegion"], "us-east-1")
        purchases = next(s for s in policy["Statement"] if s["Sid"] == "NoPurchasesPlanChangesOrLongTermKeys")
        self.assertIn("iam:CreateAccessKey", purchases["Action"])


if __name__ == "__main__":
    unittest.main()
