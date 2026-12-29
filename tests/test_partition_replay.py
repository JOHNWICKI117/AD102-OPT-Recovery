"""Public byte reconstruction, including two-ID and warp-level checks."""
from copy import deepcopy
import hashlib
import json
import unittest

import numpy as np

from tools.replay_partition_math import OUT, ROOT, compare, decode, replay, warp_code


class TestReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(OUT.read_bytes())
        cls.code = cls.data['groups'][0]['upper_sm_bits']
        cls.sms = {sm for sm, _ in cls.data['groups'][0]['hist']}

    def test_measured(self):
        summary = replay(self.data)
        self.assertEqual((summary['sm_count'], summary['checked_values']), (66, 1892352))
        self.assertEqual((summary['min_warps_per_sm'], summary['max_warps_per_sm']), (120, 136))
        for source in ('green-map', 'green-repeat'):
            baseline = json.loads((ROOT/f'experiments/{source}.json').read_bytes())
            self.assertEqual(compare(self.data, baseline), dict(same_logical_map=True, shared_pairs=33))

    def test_order_matters_even_with_identical_counts(self):
        changed = deepcopy(self.data)
        value = int(self.code, 16)
        bits = (value & -value) | ((value + 1) & ~value)
        changed['groups'][0]['upper_sm_bits'] = f'{value ^ bits:064x}'
        self.assertEqual(value.bit_count(), (value ^ bits).bit_count())
        with self.assertRaisesRegex(ValueError, 'full I/O digest mismatch'):
            replay(changed)

    def test_roundtrip(self):
        inp, out = decode(0, self.code, self.sms)
        self.assertEqual((len(inp), len(out)), (262144, 327680))
        self.assertEqual(warp_code(0, out, self.sms)['upper_sm_bits'], self.code)
        self.assertEqual(self.data['groups'][0]['gpu_sha256'],
                         hashlib.sha256(np.frombuffer(out, dtype='<u4').reshape(-1, 10)[:, :6].tobytes()).hexdigest())

    def test_mixed_warp(self):
        _, out = decode(0, self.code, self.sms)
        changed = np.frombuffer(out, dtype='<u4').reshape(-1, 10).copy()
        changed[0, 7:9] = sum(self.sms) - int(changed[0, 7])
        with self.assertRaisesRegex(ValueError, 'within a warp'):
            warp_code(0, changed.tobytes(), self.sms)

    def test_spillover(self):
        _, out = decode(0, self.code, {1000, 1001})
        with self.assertRaisesRegex(ValueError, 'partition 0'):
            warp_code(0, out, self.sms)

    def test_single_sm_rejected(self):
        _, out = decode(0, '00'*32, self.sms)
        with self.assertRaisesRegex(ValueError, 'partition 0'):
            warp_code(0, out, self.sms)

    def test_relabel(self):
        changed = deepcopy(self.data)
        changed['groups'][0]['logical_tpc'] += 1
        with self.assertRaisesRegex(ValueError, 'inconsistent'):
            replay(changed)
