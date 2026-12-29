"""Offline synthetic precision captures using the archived 66-SM placement probes."""
from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from benchmarks.partition_math import THREADS, WARPS, summarize_output
from benchmarks.precision_cases import make_cases
from tools import replay_partition_math as replay


COUNTS = {"mma_final_f16": 4*THREADS, "fp32_split": THREADS, "fp16_split": 2*THREADS}


def synthetic_group(part, sm_ids):
    """Construct a known alternating schedule without using the replay decoder."""
    inp, exact, _ = make_cases(part)
    out = np.empty((WARPS, 32, 10), dtype="<u4")
    out[:, :, :6] = exact
    out[:, :, 6] = np.arange(THREADS).reshape(WARPS, 32)
    out[0::2, :, 7:9] = min(sm_ids)
    out[1::2, :, 7:9] = max(sm_ids)
    out[:, :, 9] = part
    return inp.tobytes(), out.tobytes()


class PrecisionReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.legacy = json.loads(replay.OUT.read_bytes())
        cls.sms = [{sm for sm, _ in g["hist"]} for g in cls.legacy["groups"]]
        inputs, outputs = zip(*(synthetic_group(i, ids) for i, ids in enumerate(cls.sms)))
        cls.files = {"input.bin": b"".join(inputs), "output.bin": b"".join(outputs)}
        hashes = {k: hashlib.sha256(v).hexdigest() for k, v in cls.files.items()}
        cls.files["meta.json"] = json.dumps({"io_sha256": hashes}).encode()
        cls.folder = Path("synthetic-precision")
        # All file access for this synthetic capture is in memory.
        with patch.object(replay, "extract", return_value=("precision", cls.legacy["run"])), \
                patch.object(Path, "read_bytes", lambda path: cls.files[path.name]):
            cls.data = replay.from_capture(cls.folder)

    def test_encode_decode_all_bytes_and_component_counts(self):
        self.assertEqual(self.data["schema"], "partition-precision-v1")
        totals = replay.replay(self.data)
        self.assertEqual(totals["checked_values"], 1892352)
        self.assertEqual(totals["controls"], {
            name: dict(different_from_expected=33*n, matching_observed=0)
            for name, n in COUNTS.items()
        })
        for i, row in enumerate(self.data["groups"]):
            self.assertEqual(row["upper_sm_bits"], "aa"*32)
            inp, out = replay.decode(i, row["upper_sm_bits"], self.sms[i], mode="precision")
            for name, block in (("input.bin", inp), ("output.bin", out)):
                self.assertEqual(block, self.files[name][i*len(block):(i+1)*len(block)])
            self.assertEqual(row["control_sha256"], hashlib.sha256(make_cases(i)[2].tobytes()).hexdigest())
            self.assertEqual(row["cpu_sha256"], row["gpu_sha256"])
            self.assertNotEqual(row["gpu_sha256"], row["control_sha256"])

    def test_legacy_record_keeps_original_format(self):
        self.assertEqual(self.legacy["schema"], "partition-math-v1")
        self.assertEqual(replay.replay(self.legacy), self.legacy["summary"])
        self.assertNotIn("controls", self.legacy["summary"])
        self.assertNotIn("control_sha256", self.legacy["groups"][0])
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            replay.replay(dict(self.legacy, schema=replay.PRECISION_SCHEMA))
        with self.assertRaisesRegex(ValueError, "unknown arithmetic schema"):
            replay.replay(dict(self.data, schema="missing"))

    def test_reject_all_alternative_words(self):
        _, raw = synthetic_group(0, self.sms[0])
        bad = np.frombuffer(raw, dtype="<u4").reshape(WARPS, 32, 10).copy()
        bad[:, :, :6] = make_cases(0)[2]
        row = summarize_output(0, bad.tobytes(), mode="precision")
        self.assertIs(row["ok"], False)
        self.assertEqual(row["gpu_sha256"], row["control_sha256"])
        self.assertEqual(row["controls"], {
            name: dict(different_from_expected=n, matching_observed=n) for name, n in COUNTS.items()
        })
        with self.assertRaisesRegex(ValueError, "partition 0 mismatch"):
            replay.warp_code(0, bad.tobytes(), self.sms[0], mode="precision")

    def test_single_component_errors_distinguish_controls_from_other_faults(self):
        _, raw = synthetic_group(1, self.sms[1])
        bad = np.frombuffer(raw, dtype="<u4").reshape(WARPS, 32, 10).copy()
        control = make_cases(1)[2]
        bad[1, 2, 0] = control[1, 2, 0]
        bad[1, 3, 4] = control[1, 3, 4]
        bad.view("<u2")[1, 4, 11] = control.view("<u2")[1, 4, 11]
        bad[4, 5, 2] = 0xffffffff
        row = summarize_output(1, bad.tobytes(), mode="precision")
        self.assertIs(row["ok"], False)
        self.assertEqual((row["mma_errors"], row["fp32_errors"], row["half2_errors"]), (2, 1, 1))
        self.assertEqual([row["controls"][name]["matching_observed"] for name in COUNTS], [1, 1, 1])

    def test_ambiguous_control_cannot_pass(self):
        _, raw = synthetic_group(2, self.sms[2])
        inp, exact, control = make_cases(2)
        control[0, 0, 4] = exact[0, 0, 4]
        with patch("benchmarks.partition_math.reference_data", return_value=(inp, exact, control)):
            row = summarize_output(2, raw, mode="precision")
        self.assertEqual(row["cpu_sha256"], row["gpu_sha256"])
        self.assertIs(row["ok"], False)
        self.assertEqual(row["controls"]["fp32_split"]["different_from_expected"], THREADS - 1)

    def test_replay_rejects_bitmap_counts_or_control_digest_tampering(self):
        bad = deepcopy(self.data)
        bad["groups"][0]["upper_sm_bits"] = "55"*32
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            replay.replay(bad)
        bad = deepcopy(self.data)
        bad["groups"][2]["control_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            replay.replay(bad)
        bad = deepcopy(self.data)
        bad["summary"]["controls"]["fp16_split"]["matching_observed"] = 1
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            replay.replay(bad)

    def test_record_destination_and_schema_auto_detection(self):
        for record, explicit, destination in (
                (self.legacy, [], replay.OUT),
                (self.data, [], replay.ROOT / "experiments/partition-precision.json"),
                (self.data, ["--file", "custom.json"], Path("custom.json"))):
            with patch.object(replay, "from_capture", return_value=record), \
                    patch.object(replay, "save") as save, \
                    patch.object(Path, "read_bytes", return_value=json.dumps(record).encode()), \
                    redirect_stdout(io.StringIO()):
                replay.main(["--record", str(self.folder), *explicit])
                save.assert_called_once_with(record, destination)
        with patch.object(Path, "read_bytes", return_value=json.dumps(self.data).encode()), \
                patch.object(replay, "save") as save, redirect_stdout(io.StringIO()) as log:
            replay.main(["--file", "unrelated-name.json"])
            self.assertIn("mma_final_f16", log.getvalue())
            save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
