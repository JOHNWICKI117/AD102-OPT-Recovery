"""Independent checks of three field counts and the one-gain ambiguity."""
from copy import deepcopy
from itertools import permutations
import unittest

from tools.gr_order import analyze, build, read, reconcile


class OrderChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = read('references/community/gr-order.json')
        cls.report = build()

    def test_saved(self):
        self.assertEqual(self.report, read('experiments/gr-order.json'))

    def test_positional_warnings(self):
        ada, ampere = self.report['field']
        self.assertEqual(ada['status_counts'], [5, 6, 6, 3, 6, 6, 6])
        self.assertEqual(ampere['status_counts'], [6, 5, 6, 6, 5, 6, 6])
        self.assertEqual(ada['mismatch_rows'], [[0, 3, 5], [1, 5, 6], [3, 6, 3]])
        self.assertEqual(ampere['mismatch_rows'], [[0, 5, 6], [4, 6, 5]])
        self.assertFalse(self.report['local']['mismatch_rows'])

    def test_count_equivalent_maps(self):
        for s in [*self.report['field'], self.report['local']]:
            a = s['status_counts']
            ways = sum([a[x] for x in perm] == s['gr_counts'] for perm in permutations(range(len(a))))
            self.assertEqual(ways, s['count_preserving_bijections'])

    def test_width_mask(self):
        s = deepcopy(self.records[0])
        s['status'][3] = 4
        s['stat_gpc'] = 0
        self.assertEqual(analyze(s), self.report['field'][0])

    def test_different_multiset(self):
        result = reconcile([4, 6, 6], [5, 5, 6])
        self.assertTrue(result['total_matches'])
        self.assertFalse(result['same_multiset'])
        self.assertEqual(result['count_preserving_bijections'], 0)

    def test_incomplete(self):
        for change in ('missing', 'poison', 'wrong count', 'incorrect warning'):
            s = deepcopy(self.records[1])
            if change == 'missing':
                s['status'].pop()
            elif change == 'poison':
                s['units_words'][1] = 0xbadf5040
            elif change == 'wrong count':
                s['printed_tpc_counts'][2] -= 1
            else:
                s['reported_warnings'].pop()
            with self.assertRaises(ValueError):
                analyze(s)

    def test_all_six_cases(self):
        cases = [c for seq in self.report['hypothetical'].values() for c in seq]
        self.assertEqual(len(cases), 6)
        self.assertEqual({tuple(c['increasing_order']) for c in cases}, {(5, 5, 6, 6, 6, 6)})
        self.assertEqual({c['sorted_count_bijections'] for c in cases}, {48})
        self.assertEqual(sum(c['baseline_class'] == 'RECONF' for c in cases), 2)
        self.assertEqual(len({tuple(c['slot_order']) for c in cases}), 3)
        self.assertFalse(self.report['observed_gain'])
