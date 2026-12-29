from copy import deepcopy
import json
import unittest
from tools.replay_bound import OUT, ROOT, compare, derive, replay


class SameStream(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(OUT.read_bytes())
        cls.reference = json.loads((ROOT/'experiments/affinity.json').read_bytes())

    def setUp(self):
        self.saved = deepcopy(self.data)
        self.probes = [r for r in self.saved['run']['observations'] if 'bound' in r]

    def test_same_launch_association(self):
        result = replay(self.saved)
        self.assertEqual((result['affinity_threads'], result['activities']), (270336, 33))
        self.assertEqual(result['affinity_counts_tpc'], [[i, 5+int(i >= 3)] for i in range(6)])
        self.assertEqual(compare(self.saved, self.reference), dict(checked=33, matches=33))

    def test_context(self):
        self.probes[0]['context'] = self.probes[1]['context']
        with self.assertRaisesRegex(ValueError, 'changed context'):
            replay(self.saved)

    def test_blocks(self):
        self.probes[0]['sm_per_block'][1] = self.probes[1]['sm_per_block'][0]
        with self.assertRaisesRegex(ValueError, 'SM coverage'):
            replay(self.saved)

    def test_missing(self):
        self.saved['run']['observations'].remove(self.probes[-1])
        with self.assertRaisesRegex(ValueError, 'missing'):
            replay(self.saved)

    def test_different_capture(self):
        self.probes[0]['label'] = 71
        self.saved['summary'] = derive(self.saved['run'])
        self.assertEqual(compare(self.saved, self.reference)['matches'], 32)

    def test_different_code(self):
        self.saved['run']['build']['image_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'kernel differs'):
            compare(self.saved, self.reference)
