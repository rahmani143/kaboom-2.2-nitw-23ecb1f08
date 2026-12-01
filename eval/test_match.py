"""Run the contact sync evaluation through unittest."""

import unittest

from eval.evaluation import evaluate, evaluate_holdout, evaluate_testbench


class TestEvaluation(unittest.TestCase):
    def test_twenty_case_testbench(self):
        cases = evaluate_testbench()
        self.assertEqual(len(cases), 20)
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertEqual(case["failures"], [])

    def test_personal_email_with_conflicting_names_goes_to_review(self):
        case = next(case for case in evaluate_holdout() if case["id"] == "H01")
        self.assertEqual(case["observed"], "review")
        self.assertEqual(case["failures"], [])

    def test_synthetic_cases(self):
        cases, incorrect_merges, checks, _, baselines = evaluate()
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertEqual(case["failures"], [])
        self.assertEqual(incorrect_merges, [])
        engine, email, name = baselines
        self.assertEqual(engine["incorrect_merges"], [])
        self.assertTrue(any(pair["salesforce_name"] == "Orbital Sales Desk"
                            for pair in email["incorrect_merges"]))
        self.assertTrue(any(pair["salesforce_name"] == pair["hubspot_name"] == "David Chen"
                            for pair in name["incorrect_merges"]))
        self.assertTrue(any(pair["outcome"] == "Pending review" for pair in engine["missed_links"]))
        for label, passed in checks.items():
            with self.subTest(check=label):
                self.assertTrue(passed)
