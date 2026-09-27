import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from archspec import (  # noqa: E402
    SpecOverBudget, check_budget, estimate, validate_dataset, validate_spec,
)

SPEC_2LAYER = {"input_dim": 1, "layers": [{"kind": "linear", "units": 4},
                                          {"kind": "linear", "units": 1}],
               "seed": 0}


class TestArchSpec(unittest.TestCase):
    def test_hand_computed_params(self):
        # (1x4 + 4) + (4x1 + 1) = 13
        self.assertEqual(estimate(SPEC_2LAYER)["params"], 13)
        self.assertEqual(estimate(SPEC_2LAYER)["flops_per_sample"], 26)
        self.assertEqual(estimate(SPEC_2LAYER)["memory_bytes"], 52)

    def test_budget_rejects_before_compute(self):
        with self.assertRaises(SpecOverBudget):
            check_budget({"input_dim": 1,
                          "layers": [{"kind": "linear", "units": 64},
                                     {"kind": "linear", "units": 1}],
                          "seed": 0}, 13)
        check_budget(SPEC_2LAYER, 13)  # boundary is inclusive

    def test_validate_rejects_bad_specs(self):
        bad = [
            None,
            {},
            {"input_dim": 0, "layers": [{"kind": "linear", "units": 1}],
             "seed": 0},
            {"input_dim": 1, "layers": []},
            {"input_dim": 1, "layers": [{"kind": "conv", "units": 1}],
             "seed": 0},
            {"input_dim": 1, "layers": [{"kind": "linear", "units": 0}],
             "seed": 0},
            {"input_dim": 1, "layers": [{"kind": "linear", "units": 1}]},
        ]
        for spec in bad:
            with self.subTest(spec=spec):
                with self.assertRaises(ValueError):
                    validate_spec(spec)
        validate_spec(SPEC_2LAYER)

    def test_validate_dataset(self):
        validate_dataset({"rows": [{"x": [0.5], "y": 1.0}]}, input_dim=1)
        with self.assertRaises(ValueError):
            validate_dataset({"rows": []})
        with self.assertRaises(ValueError):
            validate_dataset({"rows": [{"x": [0.1, 0.2], "y": 1.0}]},
                             input_dim=1)
        with self.assertRaises(ValueError):
            validate_dataset({"rows": [{"x": [0.1]}]})


if __name__ == "__main__":
    unittest.main()
