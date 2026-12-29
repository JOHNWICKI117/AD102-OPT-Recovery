"""Offline M-series checks. Counterexamples only affect in-memory copies."""
from copy import deepcopy
import json
import unittest

from tools.check_chain import LAYOUTS, OUT, SOURCE, VECTORS, compare, report


class ChainComparison(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads(SOURCE.read_bytes())["findings"]["M_chain_comparison"]["rows"]
        self.records = json.loads(LAYOUTS.read_bytes())["records"]
        self.m1 = next(row for row in self.rows if row["id"] == "M1")

    def test_replay_snapshot_and_partition(self):
        result = report()
        self.assertEqual(result, json.loads(OUT.read_bytes()))
        self.assertEqual(result["totals"]["all"]["bits"], 576)
        self.assertEqual(result["totals"]["all"]["matches"], 576)
        self.assertEqual(result["totals"]["active"]["both_one"], 12)
        self.assertEqual(result["totals"]["disabled"]["both_one"], 144)
        self.assertEqual(result["differences"], [])
        self.assertEqual(result["layout_group_differences"], [])
        for field, on, off in (("DISABLE", 8, 144), ("RECONFIG", 4, 0)):
            for scope, ones in (("active", on), ("disabled", off)):
                self.assertEqual(result["fields"][field][scope],
                                 dict(bits=144, chain_ones=ones, live_ones=ones, both_one=ones,
                                      both_zero=144-ones, chain_only=0, live_only=0, xor_bits=0, matches=144))
        for key, check in result["cross_checks"].items():
            self.assertEqual(check["bits"], 288 if key == "gpc_csv_vs_layout" else 576)
            self.assertEqual(check["differences"], [])
        self.assertEqual(result["samples"]["M2"]["DISABLE"]["chain_active_ones"], [[1, 0], [2, 0]])
        self.assertEqual(result["samples"]["M4"]["RECONFIG"]["live_active_ones"], [[8, 0]])

    def test_changed_coordinates_with_same_population(self):
        self.m1["DISABLE"]["reported_live_by_gpc"][6] = 32
        result = compare(self.rows, self.records)
        active = result["fields"]["DISABLE"]["active"]
        self.assertEqual(active, dict(bits=144, chain_ones=8, live_ones=8, both_one=7, both_zero=135,
                                      chain_only=1, live_only=1, xor_bits=2, matches=142))
        self.assertEqual(result["totals"]["all"]["matches"], 574)
        self.assertEqual(result["differences"], [
            dict(id="M1", field="DISABLE", group="active", gpc=6, tpc=0, chain=1, live=0),
            dict(id="M1", field="DISABLE", group="active", gpc=6, tpc=5, chain=0, live=1),
        ])
        self.assertEqual(result["samples"]["M1"]["DISABLE"]["xor_by_gpc"][6], 33)
        self.assertEqual(result["cross_checks"]["reported_live_vs_gpc_csv"]["xor_bits"], 2)

    def test_disabled_position_kept_separate(self):
        self.m1["RECONFIG"]["chain_field_by_gpc"][0] = 1
        result = compare(self.rows, self.records)
        self.assertEqual(result["totals"]["active"]["xor_bits"], 0)
        self.assertEqual(result["totals"]["disabled"]["xor_bits"], 1)
        self.assertEqual(result["differences"], [
            dict(id="M1", field="RECONFIG", group="disabled", gpc=0, tpc=0, chain=1, live=0)
        ])

    def test_copy_and_layout_disagreement_not_added_to_primary_total(self):
        self.m1["DISABLE"]["chain_bits_by_gpc"][7] ^= 2
        self.m1["RECONFIG"]["per_gpc_csv_by_gpc"][2] ^= 4
        self.records["M1"]["opt_physical_gpc_tpc"][0][1] = 1
        result = compare(self.rows, self.records)
        self.assertEqual(result["totals"]["all"]["xor_bits"], 0)
        checks = result["cross_checks"]
        self.assertEqual(checks["chain_field_vs_bit_export"]["xor_bits"], 1)
        self.assertEqual(checks["reported_live_vs_gpc_csv"]["xor_bits"], 1)
        self.assertEqual(checks["gpc_csv_vs_layout"]["xor_bits"], 2)
        self.assertEqual(checks["gpc_csv_vs_layout"]["differences"][1]["tpc"], 1)

    def test_group_disagreement_limits_only_layout_comparison(self):
        self.records["M1"]["active_gpcs"].remove(11)
        self.records["M1"]["group_disable"] = "0x83f"
        result = compare(self.rows, self.records)
        self.assertEqual(result["layout_group_differences"][0]["id"], "M1")
        self.assertEqual(result["cross_checks"]["gpc_csv_vs_layout"]["bits"], 276)
        self.assertEqual(result["totals"]["all"]["bits"], 576)

    def test_derived_flags_and_row_order_do_not_decide_outcome(self):
        expected = compare(self.rows, self.records)
        self.m1["DISABLE"].update(fields_equal=False, nonzero_in_active_groups=[], all_bits_compared=1)
        self.records["M1"]["matches_rank_pattern"] = False
        self.assertEqual(compare(self.rows[::-1], self.records), expected)

    def test_unpaired_or_duplicate_rows_rejected(self):
        for rows in ([], self.rows[:-1], self.rows + [self.m1]):
            with self.assertRaises(ValueError):
                compare(rows, self.records)

    def test_bad_words_or_missing_planes_rejected(self):
        for vector in VECTORS:
            for value in (None, [0] * 11, [0] * 13, [False] * 12, [64] * 12, [-1] * 12, [1.0] * 12):
                with self.subTest(vector=vector, value=value), self.assertRaisesRegex(ValueError, vector):
                    rows = deepcopy(self.rows)
                    rows[0]["RECONFIG"][vector] = value
                    compare(rows, self.records)

    def test_bad_partitions_and_coordinates_rejected(self):
        for ids in ([6] * 6, [True], [12], [6, 7, 8], [0, 6, 7, 8, 9, 10, 11]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                row = dict(self.m1, active_gpcs=ids)
                compare([row], {"M1": self.records["M1"]})
        for positions in ([[0, 0]], [[6, 6]], [[6, False]], [[6, 0], [6, 0]], [[6]]):
            with self.subTest(positions=positions), self.assertRaises(ValueError):
                self.records["M1"]["opt_physical_gpc_tpc"] = positions
                compare(self.rows, self.records)


if __name__ == "__main__":
    unittest.main()
