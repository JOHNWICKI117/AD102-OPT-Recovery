from collections import Counter
from math import factorial, prod
import re
import unittest

from tools.gr_followup import common_orders
from tools.gr_gh100 import DATA, FILES, analyze, compatible_orders, extract, read, replay
from tools.verify_gr_patch import FIELD_HASH, FIELD_TEST, read_fixed


class HopperComparison(unittest.TestCase):
    def setUp(self):
        self.data = read(DATA)
        self.sections = [s for x in self.data for s in x['sections']]
        self.rows = [analyze(s) for s in self.sections]

    def test_distinct_levels(self):
        result = replay(self.data)
        self.assertEqual((result['sections'], result['raw_profiles'], result['count_profiles']), (4,3,2))
        self.assertEqual(result['ascending'], [True, False, False, False])
        self.assertEqual(result['options'], [144,1440])
        self.assertEqual(result['shared'], 48)
        self.assertEqual(result['fewest_changes'], 2)
        self.assertEqual(result['closest_orders'], [[0,1,2,3,4,7,6,5]])
        self.assertEqual(result['possible_slots'][5:], [[6,7],[6,7],[5]])

    def test_all_permutation_counts_by_independent_methods(self):
        selected = self.rows[:2]
        for group, expected in [([selected[0]],144),([selected[1]],1440),(selected,48)]:
            signatures = Counter(zip(*(r['status'] for r in group)))
            self.assertEqual(signatures, Counter(zip(*(r['gr'] for r in group))))
            self.assertEqual(prod(factorial(n) for n in signatures.values()), expected)
            # The original subset dynamic program only needs counts and enabled slot IDs.
            inputs = [dict(enabled_slots=list(range(8)), status_counts=r['status'], gr_counts=r['gr'])
                      for r in group]
            self.assertEqual(common_orders(inputs, size=8), expected)

    def test_not_a_proven_swap(self):
        maps = compatible_orders(self.rows)
        self.assertIn((0,1,2,3,4,6,7,5), maps)
        self.assertIn((0,1,2,3,4,7,6,5), maps)
        self.assertTrue(all(p[7] == 5 for p in maps))
        self.assertEqual({p[5] for p in maps}, {6,7})

    def test_ninth_bit_is_significant(self):
        self.assertEqual(self.sections[0]['status'][0], 0x108)
        self.assertEqual(self.rows[0]['status'][0], 7)
        self.sections[0]['status'][0] &= 255
        with self.assertRaisesRegex(ValueError,'GR counts'):
            analyze(self.sections[0])

    def test_conflicting_order_with_valid_totals(self):
        for s, r in zip(self.sections[1:], self.rows[1:]):
            self.assertEqual(sum(r['gr']), 66)
            self.assertEqual(sorted(r['gr']), sorted(r['status']))
            self.assertEqual(s['warnings'], [[5,8,9],[7,9,8]])
            self.assertNotEqual(list(r['gr']), sorted(r['status']))

    def test_no_silent_projection(self):
        for name, value in [('status',0x10301), ('status',0xbadf5040), ('units',0xffffffff),
                            ('ids',0xbadf5040), ('ids',0x1000), ('units',False)]:
            altered = dict(self.sections[0])
            altered[name] = [value] + altered[name][1:]
            with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                analyze(altered)

    def test_missing_or_repeated_section(self):
        self.data[1]['sections'].pop()
        with self.assertRaises(ValueError):
            replay(self.data)
        self.data[1]['sections'].append(self.sections[2])
        with self.assertRaisesRegex(ValueError,'source ranges'):
            replay(self.data)

    def test_pinned_sources_only(self):
        for folder,_ in FILES:
            with self.assertRaisesRegex(ValueError, 'pinned'):
                extract(b'unsupported report',folder)

    def test_id_residuals(self):
        self.assertEqual([row['residual_rows'] for row in self.rows], [(2,3,4,5)] + [(2,3,4,7)]*3)
        for s in self.sections:
            self.assertEqual([v & 255 for v in s['ids']], list(range(8)))
            self.assertNotEqual([v >> 8 for v in s['ids']], list(range(8)))

    def test_patch_uses_observed_values(self):
        patch = read_fixed(FIELD_TEST, FIELD_HASH)
        s = self.sections[2]
        for key in ('status', 'units', 'ids'):
            values = re.search(r'let '+key+r' = \[([^\]]+)\];', patch)[1]
            numbers = [int(x.strip(),0) for x in values.replace('+','').split(',') if x.strip()]
            self.assertEqual(numbers, s[key])
        self.assertEqual([list(map(int,r)) for r in re.findall(
            r'GR unit GPC(\d+) TPC_COUNT=(\d+) != STATUS_OPT_TPC_GPC active=(\d+)',patch)], s['warnings'])
        self.assertFalse(any(line.startswith('-') and not line.startswith('--- ') for line in patch.splitlines()))
