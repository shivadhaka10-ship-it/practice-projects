"""python -m unittest -v"""

import unittest

from evaluate import f1_score, leaky_run, load, logistic_regression, oversample, split


class EvaluationTest(unittest.TestCase):
    def setUp(self):
        self.X, self.y = load()
        self.development, self.holdout = split(list(range(len(self.y))), self.y, seed=0)

    def test_data_is_complete_and_has_no_duplicate_patients(self):
        self.assertEqual(len(self.X), 442)
        self.assertEqual(len({tuple(row) for row in self.X}), 442)

    def test_holdout_shares_no_patients_with_development(self):
        self.assertFalse(set(self.development) & set(self.holdout))
        self.assertEqual(len(self.development) + len(self.holdout), 442)

    def test_split_keeps_the_class_balance(self):
        shares = [sum(self.y[r] for r in rows) / len(rows)
                  for rows in (self.development, self.holdout)]
        self.assertAlmostEqual(*shares, delta=0.01)

    def test_oversampling_balances_by_copying_rows(self):
        rows = oversample(self.development, self.y, seed=0)
        self.assertEqual(sum(self.y[r] for r in rows) * 2, len(rows))
        self.assertEqual(set(rows), set(self.development))

    def test_original_method_tests_on_rows_it_trained_on(self):
        _, _, copied = leaky_run(self.X, self.y, self.development, seed=0)
        self.assertGreater(copied, 0.25)

    def test_f1_on_a_worked_example(self):
        # 1 right flag, 1 wrong flag, 1 missed: precision 0.5, recall 0.5
        self.assertEqual(f1_score([1, 1, 0, 0], [1, 0, 1, 0]), 0.5)

    def test_logistic_regression_learns_a_simple_rule(self):
        X = [[float(n), float(n % 3)] for n in range(40)]
        y = [int(n >= 30) for n in range(40)]
        predict = logistic_regression(X, y, list(range(40)))
        self.assertEqual((predict([2.0, 1.0]), predict([39.0, 1.0])), (0, 1))


if __name__ == "__main__":
    unittest.main()
