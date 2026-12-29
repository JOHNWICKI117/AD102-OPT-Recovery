"""Offline tests for report identities, partial masks and conditional enumeration."""
from collections import Counter
from math import comb
import unittest

from tools.compare_layouts import DECODED, compare, conditions, decoded_records, enabled, full, rank_layout


class TestLayouts(unittest.TestCase):
    def test_primary_and_partial_layouts(self):
        data = compare()
        self.assertEqual(data["counterexamples"], [])
        self.assertEqual(data["distinct_masks"], 7)
        self.assertEqual(data["distinct_physical_cut_layouts"], 6)
        self.assertEqual(data["mask_groups"], {
            "0x21f": ["H"], "0x03f": ["S", "M1", "N3", "N4", "N6"], "0x90f": ["C"],
            "0x3c9": ["M2"], "0x05f": ["M3", "M4"],
            "0x81f": ["N5"], "0x837": ["N7"]})
        for key, triple in dict(H=[5, 6, 7], S=[6, 7, 8], C=[4, 5, 6],
                                M1=[6, 7, 8], M2=[1, 2, 4], M3=[5, 7, 8],
                                M4=[5, 7, 8], N3=[6, 7, 8], N4=[6, 7, 8], N5=[5, 6, 7],
                                N6=[6, 7, 8], N7=[3, 6, 7]).items():
            with self.subTest(key=key):
                row = data["records"][key]
                self.assertEqual(row["active_gpcs"][:3], triple)
                self.assertEqual(row["opt_physical_gpc_tpc"], [[g, 0] for g in triple[:2]])
                self.assertEqual(row["reconf_physical_gpc_tpc"], [[triple[-1], 0]])
                self.assertEqual(row["opt_rank_tpc"], [[0, 0], [1, 0]])
                self.assertEqual(row["reconf_rank_tpc"], [[2, 0]])
                if key in ("H", "S", "C"):
                    self.assertEqual(row["active_tpc"], 33)
                    self.assertEqual(row["override_rank_tpc"], [])
                    self.assertEqual(row["effective_off_rank_tpc"], [[0, 0], [1, 0], [2, 0]])
                else:
                    self.assertNotIn("effective_off_rank_tpc", row)
                    if key.startswith("N"):
                        self.assertEqual(row["stated_sm"], 66)
                    else:
                        self.assertEqual(row["stated_active_tpc"], 33)

    def test_decode_source_coordinates(self):
        rows = decoded_records()
        for number, first in [(3, 247), (4, 132), (5, 212), (6, 96), (7, 165)]:
            self.assertEqual(rows[f"N{number}"]["cut_lines"],
                             {"DISABLE": [first, first + 1], "RECONFIG": first + 2})

    def test_decoded_nonzero_tpc_survives_rank_conversion(self):
        # Change one TPC at a time, keeping all three GPCs and the aggregate identical.
        head = DECODED[-1][:4]
        for position in range(3):
            pairs = [(3, 0), (6, 0), (7, 0)]
            pairs[position] = (pairs[position][0], 5)
            row = decoded_records([(*head, pairs[:2], pairs[2])])["N7"]
            self.assertFalse(row["matches_rank_pattern"])
            physical = row["opt_physical_gpc_tpc"] + row["reconf_physical_gpc_tpc"]
            ranks = row["opt_rank_tpc"] + row["reconf_rank_tpc"]
            self.assertEqual(physical, [list(pair) for pair in pairs])
            self.assertEqual(ranks[position], [position, 5])

    def test_decoded_incomplete_or_invalid_pairs_are_rejected(self):
        head = DECODED[-1][:4]
        for bad in (None, 3, (3,), (3, None), (3, True), (3, -1), (3, 6),
                    (False, 0), (1, 0), (12, 0), (6, 0)):
            for case in ([bad, (6, 0)], (7, 0)), ([(3, 0), (6, 0)], bad):
                with self.subTest(pair=bad, case=case):
                    with self.assertRaises(ValueError):
                        decoded_records([(*head, *case)])

    def test_post_state_is_not_a_new_layout(self):
        data = compare()
        self.assertEqual(data["records"]["C"]["cuda_attribute_16"], 66)
        self.assertEqual(len(data["C_post_repeats_excluded_from_counts"]), 2)
        for row in data["C_post_repeats_excluded_from_counts"]:
            self.assertEqual(row["reconf_rank_tpc"], [[2, 0]])
            self.assertEqual(row["override_rank_tpc"], [[2, 0]])
            self.assertEqual(row["effective_off_rank_tpc"], [[0, 0], [1, 0]])
            self.assertEqual(row["cuda_attribute_16"], 68)

    def test_nonmatching_layout_with_same_aggregate(self):
        # Swap the third and fourth active groups' raw RECONF positions.
        raw = {field: [0] * 12 for field in "STATUS OPT CTRL DEFECTIVE DISABLE_CP RECONF OVR".split()}
        raw.update(STAT_GPC=63, OPT_GPC_DISABLE=63, OPT_GPC_DEFECTIVE=0)
        raw["STATUS"][:6] = raw["OPT"][:6] = [63] * 6
        raw["STATUS"][6:8] = raw["OPT"][6:8] = [1, 1]
        raw["STATUS"][9] = raw["RECONF"][9] = 1
        row = full(raw)
        self.assertEqual(row["active_tpc"], 33)
        self.assertFalse(row["matches_rank_pattern"])
        self.assertEqual(row["reconf_rank_tpc"], [[3, 0]])
        raw["STATUS"][8] = 1
        with self.assertRaises(ValueError):
            full(raw)

    def test_protection_and_invalid_inputs(self):
        opt, rec, flags = [0] * 12, [0] * 12, [0] * 12
        opt[6:8], rec[8] = [1, 1], 1
        flags[2] = 1
        self.assertTrue(rank_layout(63, opt, rec, flags)["matches_rank_pattern"])
        flags[8] = 1
        self.assertFalse(rank_layout(63, opt, rec, flags)["matches_rank_pattern"])
        for wrong in (None, -1, 4096, True):
            with self.assertRaises(ValueError):
                enabled(wrong)
        for words in (rec[:-1], [64] * 12, [None] * 12, [0xbadf5040] * 12):
            with self.assertRaises(ValueError):
                rank_layout(63, opt, words, flags)

    def test_conditional_counts_by_exhaustive_mask(self):
        triples = Counter(tuple(enabled(mask)[:3]) for mask in range(4096) if mask.bit_count() == 6)
        result = conditions()
        self.assertEqual(sum(triples.values()), result["group_masks"])
        self.assertEqual(result["group_masks"], 924)
        self.assertEqual(len(triples), result["distinct_physical_triples"])
        self.assertEqual(len(triples), 84)
        for (_, _, last), count in triples.items():
            self.assertEqual(count, comb(11 - last, 3))
            self.assertEqual(count, result["masks_per_triple_by_third_gpc"][str(last)])
        self.assertEqual(result["fixed_mask_two_opt_one_rec_distinct_gpcs_tpc0"], 60)
        self.assertEqual(result["fixed_mask_if_tpc_index_free"], 12960)
