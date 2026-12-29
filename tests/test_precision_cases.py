"""Check the packed witnesses with integer products and explicit ties-to-even."""
import hashlib
import unittest

import numpy as np

from benchmarks.precision_cases import make_cases


def rounded(n, step):
    """Round positive integer numerators to a multiple of step, ties to even."""
    q, r = divmod(n, step)
    up = (2*r > step) | ((2*r == step) & ((q & 1) == 1))
    return (q + up) * step


def matrices(inp):
    """Decode each operand independently using the PTX lane-to-coordinate rules."""
    words = (inp.view("<f2")[:, :, :12].astype(np.float64) * 512)
    np.testing.assert_array_equal(words, words.astype(np.int64))
    a = np.empty((256, 16, 16), dtype=np.int64)
    b = np.empty((256, 16, 8), dtype=np.int64)
    for lane in range(32):
        group = lane // 4
        k = (lane % 4) * 2
        for i in range(8):
            row = group + (8 if (i % 4) >= 2 else 0)
            col = k + (i & 1) + (8 if i >= 4 else 0)
            a[:, row, col] = words[:, lane, i]
        for i in range(4):
            row = k + (i & 1) + (8 if i >= 2 else 0)
            b[:, row, group] = words[:, lane, i + 8]
    return a, b


class PrecisionCases(unittest.TestCase):
    def test_layout_determinism_and_ranges(self):
        for invalid in (True, -1, 34, 1.0, None):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                make_cases(invalid)
        hashes = set()
        for part in range(34):
            inp, exact, control = make_cases(part)
            for array, width in ((inp, 8), (exact, 6), (control, 6)):
                self.assertEqual(array.shape, (256, 32, width))
                self.assertEqual(array.dtype.str, "<u4")
                self.assertTrue(array.flags.c_contiguous)
            hashes.add(hashlib.sha256(inp.tobytes()).digest())
            # Check each scalar, including both members of the packed half2 word.
            for actual, alternative in ((exact.view("<f4")[:, :, :5], control.view("<f4")[:, :, :5]),
                                        (exact.view("<f2")[:, :, 10:12], control.view("<f2")[:, :, 10:12])):
                self.assertTrue(np.all(actual != alternative))
                self.assertTrue(np.all(np.any(actual > alternative, axis=(0, 1))))
                self.assertTrue(np.all(np.any(actual < alternative, axis=(0, 1))))
                for values in (actual, alternative):
                    self.assertTrue(np.all(np.isfinite(values)))
                    self.assertGreater(float(np.min(np.abs(values))), np.finfo(values.dtype).tiny)
        self.assertEqual(len(hashes), 34)
        for first, second in zip(make_cases(1), make_cases(1)):
            np.testing.assert_array_equal(first, second)

    def test_fma32_halfway_both_rounding_directions(self):
        # All products are in [1,2), so one FP32 ulp is two units of 2**-24.
        for part in range(34):
            inp, expected, split = make_cases(part)
            x, c = inp.view("<f4")[:, :, 6:].astype(np.float64).transpose(2, 0, 1)
            xn = (x * 2**23).astype(np.int64)
            cn = (c * 2**24).astype(np.int64)
            self.assertTrue(np.all((xn & 1) == 1))
            self.assertTrue(np.all((1.5*x >= 1) & (1.5*x < 2)))
            self.assertTrue(np.all((c >= -1.25) & (c <= -1.0)))
            fused = 3*xn + cn
            separate = rounded(3*xn, 2) + cn
            self.assertTrue(np.all(np.abs(fused - separate) == 1))
            for output, numerator in ((expected, fused), (split, separate)):
                observed = output.view("<f4")[:, :, 4].astype(np.float64)
                np.testing.assert_array_equal(observed * 2**24, numerator)

    def test_half_component_rounding_against_integer_grid(self):
        for part in range(34):
            inp, expected, split = make_cases(part)
            halves = (inp.view("<f2")[:, :, :12].astype(np.float64) * 512).astype(np.int64)
            p = halves[:, :, :2] * halves[:, :, 8:10]
            self.assertTrue(np.all((p >= 2**18) & (p < 2**19)))
            # On the common 2**-18 grid, product ulp=256. The low half crosses
            # 2 after the bias, the high half falls below 1. Final ulps differ.
            bias = np.array([2**17, -(2**17)])
            summed = p + bias
            self.assertTrue(np.all((summed[:, :, 0] >= 2**19) & (summed[:, :, 0] < 2**20)))
            self.assertTrue(np.all((summed[:, :, 1] >= 2**17) & (summed[:, :, 1] < 2**18)))
            quantum = np.array([512, 128])
            fused = rounded(summed, quantum)
            separate = rounded(rounded(p, 256) + bias, quantum)
            for output, numerator in ((expected, fused), (split, separate)):
                observed = output.view("<f2")[:, :, 10:12].astype(np.float64)
                np.testing.assert_array_equal(observed * 2**18, numerator)

    def test_all_mma_outputs_exact_and_off_the_half_grid(self):
        for part in range(34):
            inp, expected, split = make_cases(part)
            a, b = matrices(inp)
            for x in (a, b):
                self.assertTrue(np.all((528 <= x) & (x <= 719)))
            self.assertTrue(np.all(a[:, :, 0] % 2 == 1))
            self.assertTrue(np.all(b[:, 0, :] % 2 == 1))
            self.assertTrue(np.all(a[:, :, 1:] % 2 == 0))
            # The range and positivity bound every possible partial sum.
            self.assertLess(16 * 719**2, 2**24)
            dots = np.einsum("bik,bkj->bij", a, b, optimize=False)
            self.assertTrue(np.all(dots % 2 == 1))
            self.assertTrue(np.all((dots > 16*2**18) & (dots < 32*2**18)))
            for output, reference in ((expected, dots), (split, rounded(dots, 4096))):
                by_lane = output.view("<f4")[:, :, :4].astype(np.float64) * 2**18
                for lane in range(32):
                    row, col = lane // 4, (lane % 4) * 2
                    target = reference[:, [row, row, row+8, row+8], [col, col+1, col, col+1]]
                    np.testing.assert_array_equal(by_lane[:, lane], target)


if __name__ == "__main__":
    unittest.main()
