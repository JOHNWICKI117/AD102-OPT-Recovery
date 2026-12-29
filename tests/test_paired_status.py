"""Offline comparisons of public numeric subsets and synthetic counterexamples."""
from copy import deepcopy
import json
import unittest

from tools.paired_status import OUTPUT, compare, report


PLANES = ("STATUS", "OPT", "CTRL", "RECONF", "OVR", "DEFECTIVE", "DISABLE_CP")
MASKS = ("STAT_GPC", "OPT_GPC_DISABLE", "OPT_GPC_DEFECTIVE")


def blank():
    return {key: [0] * 12 for key in PLANES} | dict.fromkeys(MASKS, 0)


class PairedStatus(unittest.TestCase):
    def test_archived_counts_and_locations(self):
        actual = report()
        self.assertEqual(actual, json.loads(OUTPUT.read_bytes()))
        t, a, c = (actual["results"][k] for k in ("T", "A", "C"))
        self.assertEqual(t["active_by_status"], [15, 18])
        self.assertEqual(t["counts"]["OPT"],
                         dict(observed=3, status_became_active=3, opt_changed=3))
        self.assertEqual([cell["slot"] for cell in t["cells"]],
                         ["GPC0.TPC0", "GPC1.TPC0", "GPC2.TPC0"])
        for row in t["cells"]:
            self.assertFalse(row["reconf_known"])
            self.assertIsNone(row["before"]["RECONF"])
        for result, groups, protected_known in ((a, (6, 7, 8), False), (c, (4, 5, 6), True)):
            self.assertEqual(result["active_by_status"], [33, 34])
            self.assertEqual(result["counts"], {
                "OPT": dict(observed=2, status_became_active=0, opt_changed=0),
                "RECONF": dict(observed=1, status_became_active=1, opt_changed=0),
            })
            self.assertEqual([cell["slot"] for cell in result["cells"]],
                             [f"GPC{g}.TPC0" for g in groups])
            self.assertEqual(result["status_changes"],
                             [dict(slot=f"GPC{groups[-1]}.TPC0", was_off=1, now_off=0)])
            for cell in result["cells"]:
                self.assertEqual(cell["protection_known"], protected_known)
        for result in (t, a, c):
            self.assertEqual(result["model_exceptions"], [])

    def test_yellow_status_can_change_with_opt_fixed(self):
        before = blank()
        before["STATUS"][11] = before["OPT"][11] = 32
        after = deepcopy(before)
        after["STATUS"][11] = 0
        r = compare(before, after)
        self.assertEqual(r["active_by_status"], [71, 72])
        self.assertEqual(r["counts"]["OPT"], dict(observed=1, status_became_active=1, opt_changed=0))
        self.assertEqual(r["status_changes"], [dict(slot="GPC11.TPC5", was_off=1, now_off=0)])
        self.assertEqual(r["model_exceptions"],
                         [dict(phase="after", slot="GPC11.TPC5", observed=0, predicted=1)])

    def test_opt_change_alone_does_not_count_as_status_change(self):
        before = blank()
        before["STATUS"][3] = before["OPT"][3] = 2
        after = deepcopy(before)
        after["OPT"][3] = 0
        r = compare(before, after)
        self.assertEqual(r["counts"]["OPT"], dict(observed=1, status_became_active=0, opt_changed=1))
        self.assertEqual(r["status_changes"], [])
        self.assertEqual(r["model_exceptions"],
                         [dict(phase="after", slot="GPC3.TPC1", observed=1, predicted=0)])

    def test_both_directions_visible_despite_equal_count_and_bad_model(self):
        before, after = blank(), blank()
        before["STATUS"][1] = 1
        after["STATUS"][1] = 2
        r = compare(before, after)
        self.assertEqual(r["active_by_status"], [71, 71])
        self.assertEqual(r["cells"][0]["before_class"], "unclassified")
        self.assertEqual(r["status_changes"], [
            dict(slot="GPC1.TPC0", was_off=1, now_off=0),
            dict(slot="GPC1.TPC1", was_off=0, now_off=1),
        ])
        self.assertEqual(r["model_exceptions"], [
            dict(phase="before", slot="GPC1.TPC0", observed=1, predicted=0),
            dict(phase="after", slot="GPC1.TPC1", observed=1, predicted=0),
        ])

    def test_overlaps_do_not_inflate_opt_or_reconf_counts(self):
        before = blank()
        before["STATUS"][0] = before["OPT"][0] = 15
        before["DEFECTIVE"][0] = 1
        before["DISABLE_CP"][0] = 2
        before["CTRL"][0] = 4
        before["RECONF"][0] = 8
        r = compare(before, blank())
        self.assertEqual([cell["before_class"] for cell in r["cells"]],
                         ["protected", "protected", "control_or_mixed", "mixed"])
        self.assertEqual(len(r["status_changes"]), 4)
        for counts in r["counts"].values():
            self.assertEqual(counts["observed"], 0)

    def test_whole_group_change_is_separate_even_when_status_is_unchanged(self):
        before, after = blank(), blank()
        before["STAT_GPC"] = 1
        after["STAT_GPC"] = 2
        after["STATUS"][1] = 1
        r = compare(before, after)
        self.assertEqual(r["active_by_status"], [66, 66])
        self.assertEqual(r["excluded_or_changed_whole_groups"], [0, 1])
        self.assertEqual(r["status_changes"], [])
        self.assertEqual(r["cells"], [])

    def test_missing_mask_whole_row_and_missing_planes_are_conservative(self):
        before = {"STATUS": [63, 2, 0], "CTRL": [0] * 3, "OPT": [63, 2, 0]}
        after = dict(before, STATUS=[0, 0, 63])
        r = compare(before, after, groups=3)
        self.assertFalse(r["group_mask_supplied"])
        self.assertEqual(r["excluded_or_changed_whole_groups"], [0, 2])
        self.assertEqual(r["status_changes"], [dict(slot="GPC1.TPC1", was_off=1, now_off=0)])
        self.assertFalse(r["cells"][0]["protection_known"])
        self.assertIsNone(r["cells"][0]["after"]["OVR"])
        self.assertEqual(r["model_exceptions"], [])

    def test_reject_noninteger_or_out_of_range_words_and_masks(self):
        for key in PLANES + MASKS:
            for value in (True, -1, None, 0.0, "1", 1 << (6 if key in PLANES else 12)):
                bad = blank()
                if key in PLANES:
                    bad[key][0] = value
                else:
                    bad[key] = value
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    compare(blank(), bad)

    def test_reject_malformed_vectors_and_geometry(self):
        for invalid in (None, 0, [0] * 11, [0] * 13, dict.fromkeys(range(12), 0)):
            with self.subTest(vector=invalid), self.assertRaisesRegex(ValueError, "STATUS"):
                compare(dict(blank(), STATUS=invalid), blank())
        for groups, width in ((12.0, 6), (12, 6.0), (4, 6), (12, 5)):
            with self.subTest(groups=groups, width=width), self.assertRaisesRegex(ValueError, "geometry"):
                compare(blank(), blank(), groups=groups, width=width)

    def test_reject_malformed_or_mismatched_plane_sets(self):
        with self.assertRaises(ValueError):
            compare(None, blank())
        for key in ("STATUS", "OPT", "CTRL"):
            missing = blank()
            del missing[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                compare(missing, missing)
        partial = blank()
        del partial["OVR"]
        with self.assertRaises(ValueError):
            compare(blank(), partial)
        misspelled = dict(partial, ORV=[0] * 12)
        with self.assertRaises(ValueError):
            compare(misspelled, misspelled)


if __name__ == "__main__":
    unittest.main()
