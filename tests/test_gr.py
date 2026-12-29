"""Offline tests for synthetic redacted text and the archived numeric subset."""
import json
import unittest

from tools.validate_gr import OUT, decode, identity, parse_gr, report, validate


def sample():
    """Build a minimal text fixture from verified words. No device access."""
    gr = json.loads(OUT.read_bytes())["snapshot"]["gr"]
    lines = ["GR_TOPO_409604 0x00409604 = 0x08040006 (gpc_count=6 bits[4:0])",
             "GR_GPC_WINDOW 0x00502608+0x8000*g UNITS low5=TPC_COUNT"]
    labels = []
    for i, g in enumerate(gr["labels_derived_from_mask"]):
        labels.append(f"unit{i}->GPC{g}")
        words = gr["units_words"][i]
        lines.append(f"{labels[-1]} UNITS 0x{0x00502608 + i*0x8000:08x}=0x{words:08x} tpc={words & 31}")
    lines += ["GR_UNIT_TPC sum=33 (readable 6/6 GPCs) STATUS_OPT_TPC_GPC active=33/72 (MATCH)",
              "TOPO NOTE: GR_GPC_WINDOW units mapped via STATUS_OPT_GPC active_mask=0xde0 ("
              + ",".join(labels) + ")",
              "TPC die: AD102 (12 GPC x 6 TPC x 2 SM)",
              "STATUS=[" + ",".join(map(hex, gr["status"])) + "] STAT_GPC=0x21f"]
    return "\n".join(lines)


class TestGr(unittest.TestCase):
    def test_both_layouts(self):
        result = json.loads(OUT.read_bytes())
        self.assertEqual(result, report(result["snapshot"]))
        self.assertEqual(result["decoded_tpc"], [5, 5, 5, 6, 6, 6])
        self.assertEqual(result["total_tpc"], 33)
        self.assertEqual(result["layouts_matching_dense_counts"], 2)
        self.assertTrue(result["comparisons"]["local-history"]["same_mask_and_status"])
        self.assertFalse(result["comparisons"]["screenshot"]["same_mask_and_status"])
        self.assertFalse(result["snapshot"]["same_boot_proven_by_gr_log"])

    def test_encoding_and_minimal_text(self):
        for enc in ("utf-16", "utf-8-sig", "utf-8"):
            g = parse_gr(decode(sample().replace("\n", "\r\n").encode(enc)))
            self.assertEqual(validate(g), [5, 5, 5, 6, 6, 6])

    def test_invalid_words(self):
        for bad in ("0xffffffff", "0xbadf5040", "0x00440007", "0x00440004"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_gr(sample().replace("0x00440005", bad, 1))

    def test_malformed_report(self):
        for a, b in (("unit1->GPC6", "unit0->GPC6"), ("unit2->GPC7", "unit2->GPC8"),
                     ("sum=33", "sum=32"), ("active=33", "active=32"),
                     ("readable 6/6", "readable 5/6"), ("(MATCH)", "(SKIPPED)"),
                     ("tpc=5", "tpc=4"), ("0xde0", "0xfc0"), ("0x21f", "0x03f"),
                     ("gpc_count=6", "gpc_count=5"), ("0x08040006", "0x08040007"),
                     ("AD102", "AD103"), ("STATUS=[0x3f,", "STATUS=[")):
            with self.subTest(original=a, altered=b), self.assertRaises(ValueError):
                parse_gr(sample().replace(a, b, 1))

    def test_missing_or_multiple_blocks(self):
        rows = sample().splitlines()
        with self.assertRaises(ValueError):
            parse_gr("\n".join(rows[:3] + rows[4:]))
        with self.assertRaises(ValueError):
            parse_gr(sample() + "\n" + sample())

    def test_permutation_preserves_sum_but_invalidates_map(self):
        gr = parse_gr(sample())
        for key in ("units_words", "printed_tpc_counts"):
            gr[key][0], gr[key][3] = gr[key][3], gr[key][0]
        self.assertEqual(sum(gr["printed_tpc_counts"]), 33)
        with self.assertRaises(ValueError):
            validate(gr)

    def test_reject_conflicting_identity(self):
        snap = json.loads(OUT.read_bytes())["snapshot"]
        snap["device"]["bdf"]="01:00.0"  # synthetic device
        fake = {"CUDA": [{"pci": "0000:" + snap["device"]["bdf"], "multiprocessor_count": 66}],
                "NVAPI": [{"arch_rc": 0, "core_count": {"rc": 0, "count": 8448}, "die": "AD102",
                           "arch_v2": ["0x20010", "0x190", "0x2", "0xa1"],
                           "pci_ids": {"rc": 0, "ids": ["0x268910de", "0x41621458", "0xa1", "0x2689"]}}],
                "NVML": [{"nvmlDeviceGetNumGpuCores": {"rc": 0, "gpu_cores": 8448}}],
                "time": "2026-12-29"}
        identity(fake, snap["device"], 33)
        with self.assertRaises(ValueError):
            identity(fake, snap["device"], 34)
        fake["NVAPI"][0]["pci_ids"]["ids"][1] = "0x00000000"
        with self.assertRaises(ValueError):
            identity(fake, snap["device"], 33)


if __name__ == "__main__":
    unittest.main()
