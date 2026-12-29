"""CPU only. Check the emitted PTX and exact reference words without importing verify.py."""
from fractions import Fraction
import re
import struct
import unittest

from benchmarks.kernels import program


# Rational inputs, loop counts, per-thread FLOPs and first accumulator.
# All intermediates in these short tests are exactly representable.
PAIRS = [(1, 1), (Fraction(-1, 2), 1), (Fraction(1, 4), Fraction(-1, 2)),
         (Fraction(1, 2), Fraction(1, 2)), (-1, Fraction(-1, 2))]
VECTORS = {
    "fp32": (192, 16, (192, -96, -24, 48, 96)),
    "fp16x2": (192, 32, (192, -96, -24, 48, 96)),
    "mma": (128, 256, (2048, -1024, -256, 512, 1024)),
}


def decode(mode, word):
    fmt = "<f" if mode == "fp32" else "<ee"
    return tuple(map(Fraction, struct.unpack(fmt, int(word).to_bytes(4, "little"))))


def expected_words(mode, steps, case):
    x, y = PAIRS[case]
    # Multiplication length for one output element, independent of warp scheduling.
    k = 16 if mode == "mma" else 1
    delta = steps * k * x * y
    fmt = "<ee" if mode == "fp16x2" else "<f"
    words = []
    for lane in range(8):
        values = [lane + delta]
        if mode == "fp16x2":
            values.append(-lane - Fraction(steps, 4))
        word = struct.unpack("<I", struct.pack(fmt, *map(float, values)))[0]
        # MMA has packed FP16 inputs, but returns FP32 accumulators.
        if decode("fp16x2" if mode == "fp16x2" else "fp32", word) != tuple(values):
            raise AssertionError("Fixture not exactly representable")
        words.append(word)
    return words


class TestKernelProgram(unittest.TestCase):
    def test_exact_inputs_and_references(self):
        for mode, (steps, _, first) in VECTORS.items():
            for case, (x, y) in enumerate(PAIRS):
                for cc in (86, 89):
                    with self.subTest(mode=mode, case=case, cc=cc):
                        _, a, b, ref, _ = program(mode, cc, steps, case)
                        x2, y2 = (x, y) if mode == "mma" else (Fraction(-1, 2), Fraction(1, 2))
                        self.assertEqual(decode(mode, a), (x,) if mode == "fp32" else (x, x2))
                        self.assertEqual(decode(mode, b), (y,) if mode == "fp32" else (y, y2))
                        self.assertEqual(ref.tolist(), expected_words(mode, steps, case))
                        self.assertEqual(decode("fp16x2" if mode == "fp16x2" else "fp32",
                                                ref[0])[0], first[case])
                        self.assertNotIn(0xffffffff, ref.tolist())

    def test_small_steps(self):
        for mode in VECTORS:
            for steps in (1, 3):
                for case in range(5):
                    with self.subTest(mode=mode, steps=steps, case=case):
                        ref = program(mode, 89, steps, case)[3]
                        self.assertEqual(ref.tolist(), expected_words(mode, steps, case))

    def test_ptx_loop_and_operations(self):
        for mode, (steps, expected, _) in VECTORS.items():
            for cc in (86, 89):
                with self.subTest(mode=mode, cc=cc):
                    blob, _, _, _, ops = program(mode, cc, steps, 0)
                    source = blob.decode("ascii")
                    self.assertIn(f".target sm_{cc}\n", source)
                    # verify.py compiles case zero once and then changes kernel parameters.
                    for case in range(1, 5):
                        self.assertEqual(program(mode, cc, steps, case)[0], blob)
                    body = source.split("LOOP:\n")[1].split("sub.u32 %count,%count,1;")[0]
                    lines = body.strip().splitlines()
                    if mode == "mma":
                        self.assertEqual(len(lines), 2)
                        for index, inst in enumerate(lines):
                            registers = "{" + ",".join(f"%a{i}" for i in range(4*index, 4*index+4)) + "}"
                            self.assertEqual(inst, "mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32 "
                                             + registers + ", {%x,%x,%x,%x}, {%y,%y}, " + registers + ";")
                        # 16 x 8 outputs, K=16 fused products, amortized over 32 threads.
                        counted = len(lines) * (16 * 8) * (16 * 2) // 32
                    else:
                        scalar = mode == "fp32"
                        suffix = "f32" if scalar else "f16x2"
                        self.assertEqual(lines, [f"fma.rn.{suffix} %a{i},%x,%y,%a{i};" for i in range(8)])
                        counted = len(lines) * 2 * (1 if scalar else 2)
                    self.assertEqual(counted, expected)
                    self.assertEqual(ops, counted)
                    self.assertEqual(ops * steps, {"fp32": 3072, "fp16x2": 6144, "mma": 32768}[mode])

    def test_outputs_are_distinct_and_in_bounds(self):
        for mode, (steps, _, _) in VECTORS.items():
            with self.subTest(mode=mode):
                text = program(mode, 89, steps, 0)[0].decode("ascii")
                self.assertIn("mul.wide.u32 %off,%idx,36;", text)
                self.assertIn("st.global.u32 [%ptr],%sm;", text)
                stores = re.findall(r"st\.global\.u32 \[%ptr\+(\d+)\],%a(\d+);", text)
                self.assertEqual(stores, [(str(4 * (i + 1)), str(i)) for i in range(8)])
                initial = re.findall(r"mov\.b32 %a(\d+),(\d+);", text)
                self.assertEqual(len(initial), 8)
                for i, (index, word) in enumerate(initial):
                    self.assertEqual(int(index), i)
                    actual = decode("fp16x2" if mode == "fp16x2" else "fp32", word)
                    self.assertEqual(actual, (i, -i) if mode == "fp16x2" else (i,))


if __name__ == "__main__":
    unittest.main()
