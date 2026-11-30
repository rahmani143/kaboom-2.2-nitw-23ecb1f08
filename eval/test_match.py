"""Run the contact sync evaluation through unittest."""

import unittest

from eval.evaluation import evaluate


class TestEvaluation(unittest.TestCase):
    def test_synthetic_cases(self):
        cases, incorrect_merges, checks, _ = evaluate()
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertEqual(case["failures"], [])
        self.assertEqual(incorrect_merges, [])
        for label, passed in checks.items():
            with self.subTest(check=label):
                self.assertTrue(passed)
