"""Offline CPU replay and in-memory negative controls. No private files needed."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
import struct
import unittest
from unittest.mock import patch

import numpy as np

from tools import replay_matrix as replay


class MatrixDigests(unittest.TestCase):
    def setUp(self):
        self.data = replay.read(replay.OUT.read_bytes())

    def test_archived_digests_public_replay(self):
        self.assertEqual(set(self.data), {"matrix", "matrix_repeat", "repeatability"})
        self.assertEqual([len(self.data[s]) for s in replay.SEEDS], [5, 5, 13])
        for rows in self.data.values():
            for row in rows:
                self.assertEqual(set(row), {"seed", "tiles", "cpu_sha256", "gpu_sha256",
                                            "errors", "sm_count", "index_errors"})
        with patch.object(replay, "from_local", side_effect=AssertionError("private access")), \
                patch.object(replay, "reference", wraps=replay.reference) as oracle, \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(replay.main([]), 0)
            self.assertEqual(oracle.call_count, 17)
        self.assertEqual(json.loads(out.getvalue().removeprefix("CPU replay OK ")),
                         dict(rounds=23, distinct_inputs=17, checked_output_digests=46,
                              recorded_scalars=24117248, unique_input_scalars=17825792))

    def test_scalar_oracle_checks_shape_order_and_dtype(self):
        # Independent scalar Python accumulation and IEEE little-endian packing.
        rng = np.random.default_rng(71)
        a = rng.integers(-7, 8, (2, 16, 16), dtype=np.int32).tolist()
        b = rng.integers(-7, 8, (2, 16, 8), dtype=np.int32).tolist()
        values = [sum(a[z][i][k] * b[z][k][j] for k in range(16))
                  for z in range(2) for i in range(16) for j in range(8)]
        expected = hashlib.sha256(struct.pack("<256f", *values)).hexdigest()
        self.assertEqual(replay.reference(71, 2), expected)

    def test_wrong_digests_even_if_both_are_identical(self):
        for keys in [("cpu_sha256",), ("gpu_sha256",), replay.HASHES]:
            bad = deepcopy(self.data)
            for key in keys:
                bad["matrix"][0][key] = "a" * 64
            with self.subTest(keys=keys), self.assertRaisesRegex(ValueError, "sha256 mismatch"):
                replay.replay(bad)

    def test_reused_seed_still_checks_each_digest(self):
        self.data["matrix_repeat"][0]["gpu_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "matrix_repeat row 0 gpu_sha256 mismatch"):
            replay.replay(self.data)

    def test_invalid_counts_digests_and_unexpected_fields(self):
        for key, invalid in (("seed", 1230), ("tiles", 8191), ("tiles", 8192.0),
                             ("errors", False), ("errors", 1), ("index_errors", 1),
                             ("sm_count", 65), ("cpu_sha256", "x"*64), ("gpu_sha256", "0"*63),
                             ("private_note", "unpublished")):
            bad = deepcopy(self.data)
            bad["repeatability"][-1][key] = invalid
            with self.subTest(key=key, value=invalid), self.assertRaises(ValueError):
                replay.validate(bad)

    def test_duplicate_or_missing_rows_and_series(self):
        with self.assertRaises(ValueError):
            replay.read('{"errors": 0, "errors": 0}')
        with self.assertRaises(ValueError):
            replay.validate(dict(self.data, extra=[]))
        with self.assertRaises(ValueError):
            replay.validate({"matrix": self.data["matrix"]})
        self.data["matrix"][2] = self.data["matrix"][1]
        with self.assertRaises(ValueError):
            replay.validate(self.data)
        self.data["matrix"].pop()
        with self.assertRaises(ValueError):
            replay.validate(self.data)

    def test_archive_projection_preserves_only_allowed_fields(self):
        matrix = self.data["matrix"][0]
        case = dict(matrix, sm=list(range(66)), scalars=1048576, unrelated="private")
        raw = dict(ok=True, cases=[case], unrelated="private")
        self.assertEqual(replay.project(raw, "matrix"), [matrix])
        case["sm"][0] = 1
        with self.assertRaisesRegex(ValueError, "coverage"):
            replay.project(raw, "matrix")
        rep = self.data["repeatability"][0]
        case = dict(rep, scalars=1048576, indices=262144, sm_ids=list(range(66)),
                    sm_samples=[1]*65 + [262144-65], ok=True, index=0, launches=1, hidden="private")
        del case["tiles"]
        raw = dict(ok=True, cases=[case], threads=128, blocks=2048)
        self.assertEqual(replay.project(raw, "repeatability"), [rep])
        case["sm_samples"][-1] -= 1
        with self.assertRaisesRegex(ValueError, "repeatability case"):
            replay.project(raw, "repeatability")

    def test_record_is_exclusive_and_never_replaces_an_existing_output(self):
        with patch.object(replay, "OUT") as output, patch.object(replay, "replay", return_value={}), \
                patch.object(replay, "from_local", return_value=self.data) as local, \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            output.exists.side_effect = [False, True]
            self.assertEqual(replay.main(["--record"]), 0)
            self.assertEqual(replay.main(["--record"]), 1)
            output.open.assert_called_once_with("xb")
            local.assert_called_once_with()
            written = output.open.return_value.__enter__.return_value.write.call_args.args[0]
            self.assertEqual(replay.read(written), self.data)

    def test_local_mode_detects_disagreement_without_exposing_details(self):
        with patch.object(replay, "replay", return_value={}), \
                patch.object(replay, "from_local", side_effect=[self.data, {}, OSError("private_marker")]), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(replay.main(["--local"]), 0)
            self.assertEqual(replay.main(["--check", "--local"]), 1)
            self.assertEqual(replay.main(["--local"]), 1)
        self.assertNotIn("private_marker", out.getvalue() + err.getvalue())


if __name__ == "__main__":
    unittest.main()
