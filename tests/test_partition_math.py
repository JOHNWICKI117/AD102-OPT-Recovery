"""CPU-only checks of register layouts, result hashes and error accounting."""
import hashlib
import json
import struct
import unittest

import numpy as np

from benchmarks.partition_math import make_inputs, summarize_output


def scalar_words(part, warps):
    """Build the byte stream one lane at a time with Python integer arithmetic."""
    rng = np.random.default_rng(7801 + 101 * part)
    a = rng.integers(-7, 8, (warps, 16, 16), dtype=np.int32).tolist()
    b = rng.integers(-7, 8, (warps, 16, 8), dtype=np.int32).tolist()
    inputs, outputs = bytearray(), bytearray()
    for warp in range(warps):
        for lane in range(32):
            r = lane // 4
            k = 2 * (lane % 4)
            left = [a[warp][i][j + t] for i, j in ((r, k), (r+8, k), (r, k+8), (r+8, k+8))
                    for t in (0, 1)]
            right = [b[warp][j][r] for j in (k, k+1, k+8, k+9)]
            index = part * 8192 + warp * 32 + lane
            inputs.extend(struct.pack("<12efI", *left, *right, index, 0))
            dot = [sum(a[warp][i][j] * b[warp][j][col] for j in range(16))
                   for i in (r, r+8) for col in (k, k+1)]
            half0, half1 = left[0] * right[0] + 0.5, left[1] * right[1] - 0.5
            outputs.extend(struct.pack("<5f2e", *dot, (3 * index - 8) / 2, half0, half1))
    return bytes(inputs), bytes(outputs)


class PartitionMath(unittest.TestCase):
    def test_all_lane_words_against_scalar_reference(self):
        for part, warps in ((0, 1), (7, 3), (33, 4)):
            with self.subTest(part=part):
                inp, expected = make_inputs(part, warps)
                for array, width in ((inp, 8), (expected, 6)):
                    self.assertEqual(array.shape, (warps, 32, width))
                    self.assertEqual(array.dtype.str, "<u4")
                    self.assertTrue(array.flags.c_contiguous)
                left, right = scalar_words(part, warps)
                self.assertEqual(inp.tobytes(), left)
                self.assertEqual(expected.tobytes(), right)

    def test_complete_partition_and_int32_matmul(self):
        part = 32
        inp, expected = make_inputs(part)
        self.assertEqual(inp.nbytes, 8192 * 32)
        self.assertEqual(expected.nbytes, 8192 * 24)
        self.assertFalse(inp[:, :, 7].any())
        np.testing.assert_array_equal(inp.view("<f4")[:, :, 6].ravel(), np.arange(32*8192, 33*8192))
        # Independently decode the register outputs as in the matrix benchmark.
        unpacked = (expected[:, :, :4].copy().view("<f4").reshape(256, 8, 4, 2, 2)
                    .transpose(0, 3, 1, 2, 4).reshape(256, 16, 8))
        rng = np.random.default_rng(7801 + 101 * part)
        a = rng.integers(-7, 8, (256, 16, 16), dtype=np.int32)
        b = rng.integers(-7, 8, (256, 16, 8), dtype=np.int32)
        np.testing.assert_array_equal(unpacked, a @ b)
        self.assertFalse(np.array_equal(inp[:, :, :6], make_inputs(31)[0][:, :, :6]))

    def test_invalid_dimensions(self):
        for part, warps in ((-1, 1), (True, 1), (2, False), (0, 0), (0, 1.5), (2**24, 1)):
            with self.subTest(part=part, warps=warps), self.assertRaises(ValueError):
                make_inputs(part, warps)


class PartitionSummary(unittest.TestCase):
    def setUp(self):
        self.part = 2
        _, self.expected = make_inputs(self.part)
        self.out = np.empty((256, 32, 10), dtype="<u4")
        self.out[:, :, :6] = self.expected
        self.out[:, :, 6] = np.arange(8192).reshape(256, 32)
        self.out[:100, :, 7:9] = 6
        self.out[100:, :, 7:9] = 41
        self.out[:, :, 9] = self.part

    def summary(self):
        return summarize_output(self.part, self.out.tobytes())

    def test_histograms_hashes_and_serialization(self):
        result = self.summary()
        self.assertIs(result["ok"], True)
        self.assertEqual(result["threads"], 8192)
        self.assertEqual(result["partition"], self.part)
        self.assertEqual(result["hist"], [[6, 3200], [41, 4992]])
        self.assertEqual(result["hist"], result["hist_after"])
        raw = self.out.tobytes()
        values = b"".join(raw[i:i+24] for i in range(0, len(raw), 40))
        self.assertEqual(result["gpu_sha256"], hashlib.sha256(values).hexdigest())
        self.assertEqual(result["cpu_sha256"], result["gpu_sha256"])
        self.assertEqual(json.loads(json.dumps(result)), result)

    def test_per_element_errors_include_both_halves(self):
        self.out[0, 3, :4] ^= 1
        self.out[251, 5, 4] ^= 1
        self.out[5, 13, 5] ^= 0x00010001
        self.out[-1, -1, 5] ^= 0x80000000
        result = self.summary()
        self.assertIs(result["ok"], False)
        self.assertEqual((result["mma_errors"], result["fp32_errors"], result["half2_errors"]),
                         (4, 1, 3))
        self.assertNotEqual(result["cpu_sha256"], result["gpu_sha256"])
        self.assertEqual(result["index_errors"] + result["part_errors"] + result["migrations"], 0)

    def test_metadata_errors_fail_even_when_arithmetic_hashes_match(self):
        for column, key in ((6, "index_errors"), (7, "migrations"), (8, "migrations"), (9, "part_errors")):
            with self.subTest(column=column):
                self.out[7, 4, column] ^= 1
                result = self.summary()
                self.assertIs(result["ok"], False)
                self.assertEqual(result[key], 1)
                self.assertEqual(result["cpu_sha256"], result["gpu_sha256"])
                self.out[7, 4, column] ^= 1

    def test_matching_histograms_do_not_hide_changed_ids(self):
        self.out[1, 0, 8], self.out[200, 0, 8] = 41, 6
        result = self.summary()
        self.assertEqual(result["hist"], result["hist_after"])
        self.assertEqual(result["migrations"], 2)
        self.assertIs(result["ok"], False)

    def test_missing_extra_or_unwritten_sm(self):
        for value, start in ((6, 100), (65, 200), (0xffffffff, 100)):
            with self.subTest(value=value):
                self.out[100:, :, 7:9] = 41
                self.out[start:, :, 7:9] = value
                self.assertIs(self.summary()["ok"], False)

    def test_wrong_partition_and_invalid_lengths(self):
        raw = self.out.tobytes()
        mismatched = summarize_output(1, raw)
        self.assertIs(mismatched["ok"], False)
        self.assertEqual(mismatched["part_errors"], 8192)
        self.assertEqual(mismatched["fp32_errors"], 8192)
        for invalid in (b"", raw[:-1], raw+b"\0"):
            with self.subTest(size=len(invalid)), self.assertRaises(ValueError):
                summarize_output(2, invalid)


if __name__ == "__main__":
    unittest.main()
