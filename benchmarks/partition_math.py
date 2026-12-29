"""CPU-only inputs and bit-exact references for one two-SM partition."""
import hashlib

import numpy as np


WARPS = 256
THREADS = WARPS * 32


def make_inputs(part: int, warps=WARPS):
    """Return C-order little-endian words, indexed by warp, lane, register."""
    if type(part) is not int or part < 0 or type(warps) is not int or warps <= 0:
        raise ValueError("expected nonnegative partition and positive warp count")
    base = part * THREADS
    if 3 * (base + warps * 32 - 1) > 2**24:
        raise ValueError("FP32 product would exceed the exact integer range")

    rng = np.random.Generator(np.random.PCG64(7801 + part * 101))
    a = rng.integers(-7, 8, size=(warps, 16, 16), dtype=np.int32)
    b = rng.integers(-7, 8, size=(warps, 16, 8), dtype=np.int32)
    inp = np.zeros((warps, 32, 8), dtype="<u4")
    expected = np.empty((warps, 32, 6), dtype="<u4")

    # m16n8k16.row.col fragments. Within each register the first element
    # occupies the low half. The four A words cover four 8-by-8 quadrants.
    halves = inp.view("<f2")
    row, pair = divmod(np.arange(32), 4)
    for offset in (0, 1):
        k = pair * 2 + offset
        for word in range(4):
            halves[:, :, 2*word + offset] = a[:, row + 8*(word % 2), k + 8*(word // 2)]
        for word in range(2):
            halves[:, :, 8 + 2*word + offset] = b[:, k + 8*word, row]

    # Integer products, sums (magnitude <= 784) and both forms of FMA
    # are exactly representable. Store the specified float formats as bits.
    matrix = np.einsum("wik,wkj->wij", a, b, dtype=np.int64, optimize=False)
    results = expected.view("<f4")
    for word in range(4):
        results[:, :, word] = matrix[:, row + 8*(word // 2), pair*2 + word % 2]
    x = inp.view("<f4")[:, :, 6]
    x[:] = np.arange(base, base + warps*32, dtype=np.int32).reshape(warps, 32)
    results[:, :, 4] = x * np.float32(1.5) - np.float32(4)
    products = halves[:, :, :2].astype(np.float32) * halves[:, :, 8:10]
    expected.view("<f2")[:, :, 10:12] = products + np.array([0.5, -0.5], dtype=np.float32)
    return inp, expected


def reference_data(part, mode):
    """Return inputs, reference words and optional alternative rounding controls."""
    if mode == "math":
        inp, expected = make_inputs(part)
        return inp, expected, None
    if mode == "precision":
        from .precision_cases import make_cases
        return make_cases(part)
    raise ValueError("unknown arithmetic mode")


def _components(words):
    # Compare each FP16 lane separately even though both share one output word.
    return {"mma_final_f16": words[:, :, :4],
            "fp32_split": words[:, :, 4],
            "fp16_split": words.view("<u2")[:, :, 10:12]}


def _histogram(ids):
    values, counts = np.unique(ids, return_counts=True)
    return [[int(value), int(count)] for value, count in zip(values, counts)]


def summarize_output(part: int, raw: bytes, *, mode="math"):
    """Check the six output words and four metadata words for each thread.

    MMA errors count FP32 elements. Half2 errors count individual FP16 elements.
    Histograms count threads. Hashes cover only the six arithmetic words per
    thread in warp/lane order, with no metadata or stride padding.
    """
    if not isinstance(raw, bytes) or len(raw) != THREADS * 10 * 4:
        raise ValueError("expected 256 warps of 32 ten-word records")
    out = np.frombuffer(raw, dtype="<u4").reshape(WARPS, 32, 10)
    _, expected, alternative = reference_data(part, mode)
    observed = out[:, :, :6]
    before, after = out[:, :, 7], out[:, :, 8]
    hist, hist_after = _histogram(before), _histogram(after)
    cpu = hashlib.sha256(expected.tobytes()).hexdigest()
    gpu = hashlib.sha256(observed.tobytes()).hexdigest()
    errors = dict(
        mma_errors=int(np.count_nonzero(observed[:, :, :4] != expected[:, :, :4])),
        fp32_errors=int(np.count_nonzero(observed[:, :, 4] != expected[:, :, 4])),
        half2_errors=int(np.count_nonzero(observed.view("<u2")[:, :, 10:12]
                                         != expected.view("<u2")[:, :, 10:12])),
        index_errors=int(np.count_nonzero(out[:, :, 6].ravel() != np.arange(THREADS))),
        part_errors=int(np.count_nonzero(out[:, :, 9] != part)),
        migrations=int(np.count_nonzero(before != after)),
    )
    ok = (not any(errors.values()) and cpu == gpu and hist == hist_after
          and len(hist) == 2 and all(sm != 0xffffffff for sm, _ in hist))
    row = dict(partition=part, threads=THREADS, **errors, hist=hist, hist_after=hist_after,
               cpu_sha256=cpu, gpu_sha256=gpu, ok=ok)
    if alternative is not None:
        row["control_sha256"] = hashlib.sha256(alternative.tobytes()).hexdigest()
        row["controls"] = {}
        exact, measured = _components(expected), _components(observed)
        for name, other in _components(alternative).items():
            different = int(np.count_nonzero(exact[name] != other))
            matched = int(np.count_nonzero(measured[name] == other))
            row["controls"][name] = dict(different_from_expected=different, matching_observed=matched)
            if different != other.size or matched:
                row["ok"] = False
    return row
