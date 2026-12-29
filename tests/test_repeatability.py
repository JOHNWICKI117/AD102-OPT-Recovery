"""Pure CPU tests. No subprocess, GPU library, hardware probe or wall-clock wait."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np

from benchmarks import repeatability as rep


class FakeClock:
    def __init__(self):
        self.time = 0.0

    def now(self):
        return self.time

    def sleep(self, seconds):
        self.time += seconds


def successful(i, previous, timeout):
    if timeout != 8.0:
        raise AssertionError("Incorrect watchdog")
    return dict(index=i, ok=True, launches=1, sm_ids=list(range(66)), sm_count=66,
                sm_samples=[1] * 65 + [rep.WARPS * 32 - 65],
                samples=[dict(phase=phase, temp_C=64, gpu_pct=49)
                         for phase in ("start", "before_copy", "after_readback")],
                errors=0, index_errors=0, cpu_sha256="a" * 64, gpu_sha256="a" * 64,
                scalars=rep.WARPS * 128, indices=rep.WARPS * 32), b"A" * 16


class TestRepeatability(unittest.TestCase):
    def test_schedule_is_bounded(self):
        clock, rows = FakeClock(), []
        def probe(i, prev, deadline):
            self.assertEqual(prev, b"A" * 16 if i else None)
            clock.sleep(0.4)
            return successful(i, prev, deadline)
        rep.schedule(probe, rows.append, clock.now, clock.sleep)
        self.assertEqual(len(rows), 13)
        self.assertEqual([row["offset_s"] for row in rows], list(range(0, 121, 10)))
        self.assertAlmostEqual(clock.time, 120.4)
        self.assertNotIn("AAAAAAAAAAAAAAAA", str(rows))

    def test_temperature_and_utilization_edges(self):
        for position in (0, 1, 2):
            for name, value in [("temp_C", 65), ("gpu_pct", 50), ("temp_C", -1), ("gpu_pct", 101)]:
                with self.subTest(position=position, name=name):
                    clock, rows = FakeClock(), []
                    def probe(i, t, d):
                        data, handle = successful(i, t, d)
                        if i == 1:
                            data["samples"][position][name] = value
                        return data, handle
                    with self.assertRaises(rep.Stop):
                        rep.schedule(probe, rows.append, clock.now, clock.sleep)
                    self.assertEqual([r["ok"] for r in rows], [True, False])

    def test_first_bad_result_aborts(self):
        for overrides in [dict(errors=1), dict(index_errors=1), dict(ok=False),
                          dict(samples=[]), dict(sm_count=65), dict(gpu_sha256="wrong"),
                          dict(sm_ids=[0] * 66), dict(launches=2), dict(scalars=1),
                          dict(index=2), dict(indices=0), dict(sm_samples=[0]*66)]:
            with self.subTest(keys=tuple(overrides)):
                clock, rows = FakeClock(), []
                def bad(i, t, d):
                    data, handle = successful(i, t, d)
                    return {**data, **overrides}, handle
                with self.assertRaises(rep.Stop):
                    rep.schedule(bad, rows.append, clock.now, clock.sleep)
                self.assertEqual(len(rows), 1)
                self.assertFalse(rows[0]["ok"])

    def test_wrong_adapter_and_swapped_token(self):
        target = "0000:01:00.0"
        rep.check_target(target, "00000000:01:00.0", 0x268910DE, 8448, (8, 9, 66))
        for args in [("0000:02:00.0", 0x268910DE, 8448, (8, 9, 66)),
                     (target, 0x270510DE, 8448, (8, 9, 66)),
                     (target, 0x268910DE, 8704, (8, 9, 66)),
                     (target, 0x268910DE, 8448, (8, 9, 68))]:
            with self.assertRaises(rep.Stop):
                rep.check_target(target, *args)
        clock, rows = FakeClock(), []
        def changed(i, t, d):
            return successful(i, t, d)[0], b"B" * 16 if i else b"A" * 16
        with self.assertRaisesRegex(rep.Stop, "adapter changed"):
            rep.schedule(changed, rows.append, clock.now, clock.sleep)
        self.assertEqual(len(rows), 2)

    def test_explicit_pci_target(self):
        self.assertEqual(rep.normalize_target("00000000:ab:1f.0"), "0000:AB:1F.0")
        for invalid in (None, "", "01:00.0", "0000:AB:20.0", "0000:00:01.1", "0001:01:00.0"):
            with self.assertRaises(rep.Stop):
                rep.normalize_target(invalid)

    def test_watchdog_and_deadline(self):
        clock, rows = FakeClock(), []
        def slow(i, t, d):
            clock.sleep(8.1)
            return successful(i, t, d)
        with self.assertRaisesRegex(rep.Stop, "deadline exceeded"):
            rep.schedule(slow, rows.append, clock.now, clock.sleep)
        self.assertEqual(len(rows), 1)
        clock, rows = FakeClock(), []
        with self.assertRaisesRegex(rep.Stop, "total deadline"):
            rep.schedule(successful, rows.append, clock.now, lambda _: clock.sleep(155))
        self.assertEqual(len(rows), 1)

    def test_api_failure_no_retry_or_path_in_log(self):
        clock, rows = FakeClock(), []
        def fail(*args):
            raise RuntimeError("not for export")
        with self.assertRaises(rep.Stop):
            rep.schedule(fail, rows.append, clock.now, clock.sleep)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["error"], "RuntimeError")

    def test_cpu_oracle_index_and_coverage_checks(self):
        # Import the two pure transforms only. Neither matrix.run nor verify.run is called.
        with patch.object(sys, "path", [str(Path(rep.__file__).parent), *sys.path]):
            from matrix import tiles, unpack
        n = 3
        with patch.object(rep, "WARPS", n):
            packed, cpu = tiles(1229, n)
            self.assertEqual(packed.shape, (n, 32, 6))
            self.assertEqual(cpu.dtype, np.dtype("int32"))
            out = np.zeros_like(packed)
            for lane in range(32):
                for entry in range(4):
                    row = lane // 4 + 8 * (entry // 2)
                    col = 2 * (lane % 4) + entry % 2
                    out[:, lane, entry] = cpu[:, row, col].astype("<f4").view("<u4")
            indices = np.arange(n * 32, dtype="<u4").reshape(n, 32)
            out[:, :, 4] = indices % 66
            out[:, :, 5] = indices
            rep.check_result(rep.verify_arrays(out, cpu, unpack))
            out[0, 1, 5] = 0
            out[0, 2, 0] ^= 1
            result = rep.verify_arrays(out, cpu, unpack)
            self.assertEqual((result["errors"], result["index_errors"]), (1, 1))
            with self.assertRaises(rep.Stop):
                rep.check_result(result)
