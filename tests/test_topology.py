"""Exercise the decoder with transcribed and deliberately altered masks."""
from pathlib import Path
import re
import unittest

from tools.topology import analyze

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "experiments/screenshot.txt").read_text(encoding="utf-8")


def change(field, row, value, text=TEXT):
    def patch(match):
        words = match[1].split(", ")
        words[row] = f"0x{value:08x}"
        return field + "=[" + ", ".join(words) + "]"
    return re.sub(r"\b" + field + r"=\[([^\]]+)\]", patch, text)


def block(text):
    return analyze(text.encode())["blocks"][0]


class TestTopology(unittest.TestCase):
    def test_transcription(self):
        data = block(TEXT)
        self.assertEqual(data["issues"], [])
        self.assertEqual(data["active_tpc"], 33)
        self.assertEqual(data["expected_sm"], 66)
        self.assertEqual(data["whole_gpcs"], list(range(6)))
        self.assertEqual(data["opt_only"], ["GPC6.TPC0", "GPC7.TPC0"])
        self.assertEqual(data["reconf_only"], ["GPC8.TPC0"])
        self.assertEqual(data["protected"], [])

    def test_local_history(self):
        path = ROOT / "dumps/history/local-tpc.txt"
        # H, transcribed from the historical local report L662-666, for offline CI.
        sample = """TPC die: AD102
STATUS=[0x3f,0x3f,0x3f,0x3f,0x3f,0x1,0x1,0x1,0x0,0x3f,0x0,0x0]
OPT=[0x3f,0x3f,0x3f,0x3f,0x3f,0x1,0x1,0x0,0x0,0x3f,0x0,0x0]
CTRL=[0x0,0x0,0x0,0x0,0x0,0x0,0x0,0x0,0x0,0x0,0x0,0x0] STAT_GPC=0x21f
DEFECTIVE=[0x0,0x0,0x0,0x20,0x0,0x0,0x0,0x0,0x0,0x10,0x0,0x0]
DISABLE_CP=[0x0,0x0,0x0,0x20,0x0,0x0,0x0,0x0,0x0,0x10,0x0,0x0]
RECONF=[0x0,0x0,0x0,0x0,0x0,0x0,0x0,0x1,0x0,0x0,0x0,0x0]
OVR=[0x0,0x0,0x0,0x0,0x0,0x0,0x0,0x0,0x0,0x0,0x0,0x0]
OPT_GPC_DISABLE=0x21f OPT_GPC_DEFECTIVE=0x0
"""
        report = analyze(sample.encode())
        self.assertTrue(report["consistent"])
        data = report["blocks"][0]
        if path.is_file():
            original = analyze(path.read_bytes())
            self.assertTrue(original["consistent"])
            self.assertEqual(original["blocks"][0]["raw"], data["raw"])
        self.assertEqual(data["expected_sm"], 66)
        self.assertEqual(data["whole_gpcs"], [0, 1, 2, 3, 4, 9])
        self.assertEqual(data["opt_only"], ["GPC5.TPC0", "GPC6.TPC0"])
        self.assertEqual(data["reconf_only"], ["GPC7.TPC0"])
        self.assertEqual(data["protected"], ["GPC3.TPC5", "GPC9.TPC4"])

    def test_repeated_utf16_and_ansi(self):
        text = TEXT.replace("STATUS", "\x1b[33mSTATUS\x1b[0m")
        report = analyze((text + text).encode("utf-16"))
        self.assertEqual(report["block_count"], 2)
        self.assertTrue(report["consistent"])

    def test_different_blocks(self):
        report = analyze((TEXT + change("DISABLE_CP", 6, 1)).encode())
        self.assertFalse(report["consistent"])
        self.assertFalse(report["same_masks"])

    def test_unreadable(self):
        for key in ["STATUS", "DEFECTIVE", "DISABLE_CP", "OVR", "RECONF", "OPT", "CTRL"]:
            with self.subTest(field=key):
                data = block(change(key, 8, 0xBADF5040))
                self.assertTrue(data["issues"])
                self.assertEqual(data["reconf_only"], [])
                if key == "STATUS":
                    self.assertIsNone(data["expected_sm"])

    def test_invalid_width_and_missing_vector(self):
        self.assertTrue(block(change("RECONF", 8, 0x41))["issues"])
        self.assertTrue(block(TEXT.replace("DEFECTIVE=[", "MISSING=["))["issues"])
        self.assertTrue(block(TEXT.replace("0x0000003f, ", "", 1))["issues"])

    def test_mixed_and_control_are_distinct(self):
        ctrl = block(change("CTRL", 8, 1))
        self.assertEqual(ctrl["rows"][8]["cells"][0], "CTRL")
        self.assertEqual(ctrl["reconf_only"], [])
        both = block(change("RECONF", 6, 1))
        self.assertEqual(both["rows"][6]["cells"][0], "MIXED")
        self.assertNotIn("GPC6.TPC0", both["opt_only"])

    def test_effective_rec_and_mismatch(self):
        data = block(change("OVR", 8, 1))
        self.assertTrue(data["issues"])
        self.assertEqual(data["reconf_only"], [])
        updated = change("STATUS", 8, 0, change("OVR", 8, 1)).split("total:")[0]
        self.assertEqual(block(updated)["issues"], [])
        self.assertEqual(block(updated)["expected_sm"], 68)

    def test_protected_within_group(self):
        data = block(change("DISABLE_CP", 3, 32))
        self.assertEqual(data["protected"], ["GPC3.TPC5"])
        self.assertEqual(data["rows"][3]["cells"], ["GROUP"] * 5 + ["DEF"])
        self.assertEqual(data["expected_sm"], 66)

    def test_duplicate_mask_rejected(self):
        data = block(TEXT + "STAT_GPC=0x0000021f\n")
        self.assertTrue(data["issues"])
        self.assertIsNone(data["active_tpc"])

    def test_reject_truncated_matrix_and_wrong_total(self):
        self.assertTrue(block(TEXT + "GPC0 [OFF] 0 TPC / 0 SM\n")["issues"])
        self.assertTrue(block(TEXT.replace("66/144", "68/144"))["issues"])

    def test_other_die_and_empty(self):
        for text in ["", TEXT.replace("AD102", "GA102")]:
            with self.assertRaises(ValueError):
                analyze(text.encode())


if __name__ == "__main__":
    unittest.main()
