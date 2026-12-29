"""CPU-only rounding witnesses for a 256-warp partition_math launch.

Input words 0..5 retain the FP16 fragments from PTX ISA section 9.7.16.5.8.
Words 6 and 7 hold FP32 x and c for fma.rn.f32(x, 1.5, c).
All arrays use the little-endian lane layout of partition_math.py.

expected[...,:4] is the exact dot product in FP32. split[...,:4] rounds
that final result once to FP16 then widens it to FP32. This is a control
for output precision, not a simulation of any particular reduction tree.
For both FMA paths, split rounds the product to the operand precision before
adding the bias, then rounds again. expected rounds only the final result.

PTX ISA references
https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#warp-level-matrix-fragment-mma-16816-float
https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#warp-level-matrix-instructions-mma
https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#floating-point-instructions-fma
https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#half-precision-floating-point-instructions-fma
"""
from functools import lru_cache

import numpy as np


WARPS = 256
THREADS = WARPS * 32
SCALE = 512
BIAS = np.array([0.5, -0.5], dtype=np.float64)


@lru_cache(maxsize=3)
def _witnesses(kind):
    """Select integer numerators for exact, normal half inputs and outputs."""
    # Low half: products in [1.5625, 2) cross 2 after +0.5.
    # High half: products in (1, 1.5) fall below 1 after -0.5.
    low, high, bias = (528, 624, -0.5) if kind == "high" else (640, 720, 0.5)
    first = kind == "first"
    a = np.arange(low + int(first), high, 2, dtype=np.int32)
    b = np.arange(low + int(first), high, 2 if first else 1, dtype=np.int32)
    product = a[:, None] * b[None, :] / (SCALE * SCALE)
    fused = (product + bias).astype(np.float16)
    separate = (product.astype(np.float16).astype(np.float64) + bias).astype(np.float16)
    i, j = np.nonzero(fused != separate)
    return np.column_stack((a[i], b[j]))


def make_cases(part: int):
    """Return (input, expected, split) with word widths (8, 6, 6) per lane."""
    if type(part) is not int or not 0 <= part < 34:
        raise ValueError("partition must be an integer from 0 to 33")
    rng = np.random.Generator(np.random.PCG64(7801 + 101 * part))
    inp = np.empty((WARPS, 32, 8), dtype="<u4")
    expected = np.empty((WARPS, 32, 6), dtype="<u4")
    split = np.empty_like(expected)

    # A[:, :, 0] and B[:, 0, :] are odd. All remaining columns of A
    # are even. Each dot numerator is therefore odd, even after replacing
    # the diagonal pairs used by the packed half FMA below.
    a = 2 * rng.integers(264, 360, size=(WARPS, 16, 16), dtype=np.int32)
    b = rng.integers(528, 720, size=(WARPS, 16, 8), dtype=np.int32)
    a[:, :, 0] += 1
    b[:, 0, :] |= 1
    for k in range(8):
        pool = _witnesses("first" if k == 0 else "high" if k % 2 else "low")
        chosen = pool[rng.integers(len(pool), size=(WARPS, 8))]
        a[:, :8, k] = chosen[:, :, 0]
        b[:, k, :] = chosen[:, :, 1]

    # Each lane holds two consecutive K entries per packed register.
    lanes = inp.view("<f2")
    for word, (row, k) in enumerate(((0, 0), (8, 0), (0, 8), (8, 8))):
        values = a[:, row:row+8, k:k+8].reshape(WARPS, 32, 2)
        lanes[:, :, 2*word:2*word+2] = values / SCALE
    for word, k in enumerate((0, 8)):
        values = b[:, k:k+8, :].transpose(0, 2, 1).reshape(WARPS, 32, 2)
        lanes[:, :, 8+2*word:10+2*word] = values / SCALE

    # Any order of summation has a positive numerator <= 16*719**2 < 2**24.
    # With denominator 2**18 this fits FP32 exactly. The result is in (16,32),
    # where FP16 spacing is 2**-6, so an odd numerator always lies off that grid.
    numerators = a.astype(np.int64) @ b.astype(np.int64)
    dots = numerators / (SCALE * SCALE)
    fragments = dots.reshape(WARPS, 2, 8, 4, 2).transpose(0, 2, 3, 1, 4).reshape(WARPS, 32, 4)
    expected.view("<f4")[:, :, :4] = fragments
    split.view("<f4")[:, :, :4] = fragments.astype(np.float16)

    # Odd significands make x*1.5 exactly halfway between two normal FP32
    # numbers in [1,2). Cancellation with c leaves a value in (0.25,1),
    # where both the exact sum and the separately rounded sum fit exactly.
    index = part * THREADS + np.arange(THREADS, dtype=np.uint32).reshape(WARPS, 32)
    inp[:, :, 6] = 0x3f800001 + 2 * index
    c = -1.0 - rng.integers(0, 128, size=(WARPS, 32)) / SCALE
    inp.view("<f4")[:, :, 7] = c
    product = inp.view("<f4")[:, :, 6].astype(np.float64) * 1.5
    expected.view("<f4")[:, :, 4] = product + c
    split.view("<f4")[:, :, 4] = product.astype(np.float32).astype(np.float64) + c

    # Low and high half witnesses already occupy A0/B0 in each lane.
    p = lanes[:, :, :2].astype(np.float64) * lanes[:, :, 8:10].astype(np.float64)
    expected.view("<f2")[:, :, 10:12] = p + BIAS
    split.view("<f2")[:, :, 10:12] = p.astype(np.float16).astype(np.float64) + BIAS
    return inp, expected, split
