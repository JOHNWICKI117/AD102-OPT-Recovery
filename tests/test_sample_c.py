"""Offline regression checks using only sample C and in-memory perturbations."""
from copy import deepcopy
import json
import unittest

from tools.check_sample_c import MASKS, SAMPLE, VECTORS, validate


class SampleC(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(SAMPLE.read_bytes())
        self.files = self.data["files"]

    def test_one_report_two_post_readouts(self):
        report = validate(self.data)
        self.assertEqual(report["source_event_count"], 1)
        self.assertFalse(report["sm_id_and_arithmetic_verified"])
        self.assertFalse(report["opt_changed"])
        self.assertEqual(report["paired_changes"], ["STATUS[6]", "OVR[6]"])
        pre, post, repeat = report["phases"].values()
        self.assertEqual([p["cuda_sm_count"] for p in (pre, post, repeat)], [66, 68, 68])
        self.assertEqual([p["diagnostic"] for p in (pre, post, repeat)],
                         ["0.9.12-ad102.1", "0.9.12-ad102.1", "0.9.13"])
        self.assertEqual(pre["active_by_gpc"], [0, 0, 0, 0, 5, 5, 5, 6, 0, 6, 6, 0])
        self.assertEqual(post["active_by_gpc"], [0, 0, 0, 0, 5, 5, 6, 6, 0, 6, 6, 0])
        for p in (pre, post, repeat):
            self.assertEqual(p["opt_only"], ["GPC4.TPC0", "GPC5.TPC0"])
            self.assertEqual(p["protected_union"], 13)

    def test_every_plane_requires_12_six_bit_integers(self):
        for key in VECTORS:
            for bad in (True, -1, 0x40, 0xBADF5040, 0x10301, None, 0.0):
                with self.subTest(key=key, bad=bad), self.assertRaisesRegex(ValueError, "six-bit"):
                    d = deepcopy(self.data)
                    d["files"][0]["raw"][key][5] = bad
                    validate(d)
            with self.assertRaisesRegex(ValueError, "twelve"):
                d = deepcopy(self.data)
                d["files"][0]["raw"][key].pop()
                validate(d)

    def test_group_mask_width(self):
        for name in MASKS:
            d = deepcopy(self.data)
            d["files"][2]["raw"][name] |= 1 << 12
            with self.assertRaisesRegex(ValueError, "mask width"):
                validate(d)

    def test_protection_columns_not_interchangeable(self):
        # Their union is identical after this corruption.
        for i in (0, 2, 4):
            self.files[i]["raw"]["DISABLE_CP"][0] = 63
        with self.assertRaisesRegex(ValueError, "DISABLE_CP"):
            validate(self.data)

    def test_protection_on_active_tpc(self):
        self.files[2]["raw"]["DEFECTIVE"][6] = 1
        with self.assertRaisesRegex(ValueError, "protection on active"):
            validate(self.data)

    def test_layer_contradiction(self):
        self.files[2]["raw"]["STATUS"][6] = 1
        with self.assertRaisesRegex(ValueError, "layer disagreement"):
            validate(self.data)

    def test_counts_must_agree_at_each_phase(self):
        for i in (0, 2, 4):
            for name in ("cuda_sm_count", "reported_sm", "reported_tpc", "gr_unit_tpc"):
                d = deepcopy(self.data)
                d["files"][i + int(name == "cuda_sm_count")][name] += 1
                with self.subTest(i=i, field=name), self.assertRaisesRegex(ValueError, name):
                    validate(d)

    def test_equal_counts_do_not_allow_merging_other_topologies(self):
        # Swapping GPC4 and GPC7 keeps all phase totals, counts and formulae intact.
        for i in (0, 2, 4):
            for key in VECTORS:
                row = self.files[i]["raw"][key]
                row[4], row[7] = row[7], row[4]
        with self.assertRaisesRegex(ValueError, "initial topology"):
            validate(self.data)

    def test_post_versions_cannot_disagree_even_if_totals_agree(self):
        for key in ("STATUS", "OPT"):
            self.files[4]["raw"][key][5] = 2
        with self.assertRaisesRegex(ValueError, "post-state arrays differ"):
            validate(self.data)

    def test_changed_opt_at_equal_total_rejected(self):
        for i in (2, 4):
            for key in ("STATUS", "OPT"):
                self.files[i]["raw"][key][5] = 2
        with self.assertRaisesRegex(ValueError, "paired changes"):
            validate(self.data)

    def test_provenance_version_and_target(self):
        for key, invalid in (("sha256", "0" * 64), ("target_bdf_match", False),
                             ("role", self.files[2]["role"]), ("url", self.files[2]["url"])):
            d = deepcopy(self.data)
            d["files"][4][key] = invalid
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(d)
        self.data["gpu"]["subsystem"] = "other"
        with self.assertRaisesRegex(ValueError, "identity"):
            validate(self.data)

    def test_missing_input_and_duplicate_phase(self):
        for mutate in ("remove", "duplicate"):
            d = deepcopy(self.data)
            if mutate == "remove":
                d["files"].pop()
            else:
                d["files"][4] = d["files"][2]
            with self.assertRaises(ValueError):
                validate(d)


if __name__ == "__main__":
    unittest.main()
