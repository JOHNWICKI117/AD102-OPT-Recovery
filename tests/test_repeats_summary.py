"""Offline tests. Private archives, CUDA and NumPy are not required."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import summarize_repeats as sr


def raw_fixture(doc):
    """Synthetic private wrapper around the published numeric records."""
    rows = []
    for item in doc["rounds"]:
        row = {k: item[k] for k in sr.FIELDS}
        row.update(ok=True, uuid_match=True, pci="private", device="268910DE",
                   cc=[8, 9], cuda_sm=66, nvml_cores=8448, ptx_sha256="a" * 64,
                   cpu_sha256="b" * 64, gpu_sha256="b" * 64, start="private",
                   sm_ids=list(range(0, 132, 2)), sm_samples=[3968] * 65 + [4224],
                   samples=[dict(phase=name, utc="private", temp_C=temp, gpu_pct=load)
                            for name, temp, load in zip(sr.PHASES, item["temp_C"], item["gpu_pct"])])
        rows.append(row)
    return dict(sr.CONFIG, ok=True, pci="private", cases=rows, sources={"private": "private"})


def write_fake(folder, report, lines=None):
    (folder / "repeatability.json").write_bytes(json.dumps(report).encode())
    rows = report["cases"] if lines is None else lines
    (folder / "samples.jsonl").write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in rows))


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self.public = json.loads(sr.OUTPUT.read_bytes())

    def test_public_without_private_files(self):
        with patch.object(sr, "select_local", side_effect=AssertionError), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(sr.main(["--check"]), 0)
        totals = self.public["totals"]
        self.assertEqual(totals["scalars"], 13 * 8192 * 16 * 8)
        self.assertEqual(totals["indices"], 13 * 8192 * 32)
        self.assertEqual(totals["sensor_samples"], 39)
        self.assertEqual(totals["errors"] + totals["index_errors"], 0)
        self.assertEqual(totals["full_sm_count_rounds"], 13)
        self.assertEqual([r["seed"] for r in self.public["rounds"]], list(range(1229, 13194, 997)))

    def test_reject_changed_totals_and_extra_keys(self):
        self.public["totals"]["indices"] -= 1
        with self.assertRaises(ValueError):
            sr.check_public(self.public)
        self.public["totals"]["indices"] += 1
        self.public["rounds"][2]["extra"] = "private"
        with self.assertRaises(ValueError):
            sr.check_public(self.public)

    def test_reject_incomplete_or_inconsistent_case(self):
        rows = self.public["rounds"]
        with self.assertRaises(ValueError):
            sr.summarize(rows[:-1])
        for key, value in (("index", True), ("launches", True), ("seed", 1229),
                           ("scalars", 0), ("indices", 0), ("sm_count", 65),
                           ("errors", 1), ("index_errors", 1), ("output_words_equal", False),
                           ("temp_C", [64, 65, 64]), ("gpu_pct", [0, 50, 0]),
                           ("temp_C", [41]), ("offset_s", 9.99), ("elapsed_s", 8.01),
                           ("elapsed_s", float("nan")), ("copy_launch_sync_readback_ms", 0)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                sr.summarize([rows[0], {**rows[1], key: value}, *rows[2:]])

    def test_raw_consistency_and_privacy(self):
        report = raw_fixture(self.public)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_fake(folder, report)
            doc = sr.from_local(folder)
            self.assertEqual(doc, self.public)
            self.assertNotIn("private", sr.canonical(doc))
            self.assertNotIn("a" * 64, sr.canonical(doc))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(sr.main(["--check", "--local", tmp]), 0)
            write_fake(folder, report, report["cases"][:-1])
            with self.assertRaises(ValueError):
                sr.from_local(folder)
            report["cases"][0]["samples"][0]["temp_C"] -= 1
            write_fake(folder, report)
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(sr.main(["--check", "--local", tmp]), 1)
            self.assertNotIn(tmp, err.getvalue())

    def test_bad_inputs_even_when_both_files_agree(self):
        with tempfile.TemporaryDirectory() as tmp:
            for field, value in (("ok", False), ("uuid_match", False), ("pci", "changed"),
                                 ("sm_ids", [2] * 66), ("sm_samples", [1] * 66),
                                 ("cpu_sha256", "c" * 64), ("ptx_sha256", "d" * 64),
                                 ("samples", [])):
                report = raw_fixture(self.public)
                report["cases"][-1][field] = value
                write_fake(Path(tmp), report)
                with self.subTest(field=field), self.assertRaises(ValueError):
                    sr.from_local(Path(tmp))

    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            sr.read_json('{"ok":false,"ok":true}')


if __name__ == "__main__":
    unittest.main()
