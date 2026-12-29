import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from tools.fit_logical_order import EXPERIMENTS, fit, formula, pair_order, report


class LogicalOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads((EXPERIMENTS / "green-map.json").read_bytes())
        cls.rows = sorted(data["summary"]["rows"], key=lambda r: r["logical_tpc"])
        cls.fitted = fit(cls.rows)

    def test_observed_scan(self):
        f = self.fitted
        self.assertEqual(f["identity_mismatches"], 32)
        self.assertEqual(f["length_vectors_tested_per_modulus"], 56)
        self.assertEqual([s["modulus"] for s in f["modulus_scan"]], list(range(1, 34)))
        self.assertEqual([(s["modulus"], s["exact_vectors"]) for s in f["modulus_scan"]
                          if s["exact_vectors"]], [(1, 56), (3, 1)])
        self.assertEqual([(s["modulus"], s["start_residue"]) for s in f["modulus_scan"]
                          if s["exact_vectors_free_start"] == 1], [(2, 1), (3, 0), (6, 3)])
        candidate, = f["run_candidates"]
        self.assertEqual(f["modulus_scan"][1]["six_run_lengths"], candidate["lengths"])
        self.assertEqual(f["modulus_scan"][5]["six_run_lengths"], candidate["lengths"])
        self.assertEqual(candidate["modulus"], 3)
        self.assertEqual(candidate["min_pair_mismatches"], 0)
        self.assertEqual(candidate["best_parameters"], [{"shift": 15, "phase": 0}])
        predicted = formula(candidate["lengths"], 3, 15, 0)
        self.assertEqual(predicted, f["pair_order_by_logical_tpc"])

    def test_projection_and_unordered_inputs(self):
        projected = [{"logical_tpc": r["logical_tpc"], "sm_ids": r["sm_ids"][::-1]}
                     for r in reversed(self.rows)]
        self.assertEqual(fit(projected), self.fitted)

    def test_bad_rows_rejected(self):
        for key, bad in [("logical_tpc", True), ("logical_tpc", -1),
                         ("logical_tpc", 1), ("logical_tpc", len(self.rows)),
                         ("sm_ids", [1, 2]), ("sm_ids", [0, 2]), ("sm_ids", [0]),
                         ("sm_ids", [False, 1]), ("sm_ids", self.rows[1]["sm_ids"])]:
            with self.subTest(key=key, bad=bad):
                changed = deepcopy(self.rows)
                changed[0][key] = bad
                with self.assertRaises(ValueError):
                    pair_order(changed)

    def test_identity_control(self):
        rows = [{"logical_tpc": i, "sm_ids": [2*i, 2*i+1]} for i in range(len(self.rows))]
        self.assertEqual(fit(rows)["run_candidates"], [])

    def test_permutation_preserving_residues_breaks_full_model(self):
        rows = deepcopy(self.rows)
        rows[0]["sm_ids"], rows[1]["sm_ids"] = rows[1]["sm_ids"], rows[0]["sm_ids"]
        new = fit(rows)["run_candidates"][0]
        self.assertEqual(new["lengths"], self.fitted["run_candidates"][0]["lengths"])
        self.assertGreater(new["min_pair_mismatches"], 0)

    def test_history_is_comparison_only(self):
        actual = report(EXPERIMENTS)
        prior = actual["same_board_comparison"]
        self.assertEqual(prior["matching_moduli"], [3])
        alternative = list(reversed(prior["decoded_tpc"]))
        with patch("pathlib.Path.read_bytes", side_effect=[
            json.dumps({"summary": {"rows": self.rows}}).encode(),
            json.dumps({"decoded_tpc": alternative}).encode(),
        ]):
            altered = report(EXPERIMENTS)
        self.assertEqual(actual["fit"], altered["fit"])
        self.assertEqual(altered["same_board_comparison"]["matching_moduli"], [])


if __name__ == "__main__":
    unittest.main()
