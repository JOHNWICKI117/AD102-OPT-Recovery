"""Small exhaustive checks for the mask counts, plus the published numeric projections."""
from collections import Counter
from copy import deepcopy
from itertools import combinations, product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools import tu104_pair as t


class TestTU104(unittest.TestCase):
    def test_geometry(self):
        self.assertEqual(t.decode([0x3f, 0x31, 0x31, 0x31, 0x31, 0x32], 1),
                         [0, 14, 14, 14, 14, 13])
        self.assertEqual(t.decode([0]*6, 2), [15, 0, 15, 15, 15, 15])
        for words, mask in [([0]*5, 0), ([64]*6, 0), ([True]*6, 0), ([0]*6, 64)]:
            with self.assertRaises(ValueError):
                t.decode(words, mask)

    def test_change_class(self):
        d = t.split([0, 1, 7, 4, 0, 0], [1, 2, 7, 0, 0, 0])
        self.assertEqual(d, dict(new_group=[(0, 0)], continuing_group=[(1, 1)],
                                 lost=[(1, 0), (3, 2)]))
        self.assertEqual(t.matrix(['[ ON] [DEF] [OFF] [ ON]']*6),
                         dict(active_masks=[9]*6, def_labels=[2]*6))
        with self.assertRaises(ValueError):
            t.matrix(['[ ON] [DEF] [??] [ ON]']*6)

    def test_dp_exhaustive(self):
        # All compatible lower/upper bounds on three rows of two bits.
        bounds = [(i, j) for i, j in product(range(4), repeat=2) if i & j == i]
        for pairs in product(bounds, repeat=3):
            low, high = zip(*pairs)
            counts = Counter()
            for word in product(range(4), repeat=3):
                if all(a & x == a and x & b == x for a, x, b in zip(low, word, high)):
                    counts[sum(map(bool, word)), sum(x.bit_count() for x in word)] += 1
            for g, n in product(range(4), range(7)):
                self.assertEqual(t.possibilities(low, high, g, n), counts[g, n])
        with self.assertRaises(ValueError):
            t.possibilities([1], [2], 1, 1)

    def test_intermediate(self):
        d = t.read(t.RECORD)
        start = d['captures']['30']['active_masks']
        end = d['captures']['44']['active_masks']
        # Direct enumeration over subsets of the actual endpoint.
        a, b = t.mask_cells(start), t.mask_cells(end)
        middle = [set(x) for x in combinations(b, 18) if len({g for g, _ in x}) == 5]
        self.assertEqual(len(middle), 42)
        self.assertEqual([x for x in middle if a <= x], [t.mask_cells(d['table_36']['active_masks'])])
        self.assertEqual(t.alternatives(start, end),
                         {'36_fixed_groups': 190, '36_keep_start': 10,
                          '36_subset_of_44': 42, '36_between_endpoints': 1,
                          '44_any': 276, '44_keep_start': 36, '46_keep_44': 2})

    def test_evidence_links(self):
        d = t.read(t.RECORD)
        r = t.replay(d)
        self.assertIsNone(r['paired_tu104_per_tpc_opt'])
        self.assertEqual(r['prior']['T']['opt']['status_became_active'], 3)
        self.assertFalse(r['verified_ada_recovery'])
        self.assertEqual(r['rate_matches']['30'], ['stock_oc'])
        self.assertEqual(r['ratios_to_44']['stock'], [1.3235, 2.6153])
        self.assertEqual(r['ratios_to_44']['stock_oc'], [1.2462, 2.4521])
        self.assertEqual(r['step_wmma_per_sm'], [2.0111, 0.8866])
        for key in ('30', '44', '48'):
            c = r['clock_tests'][key]
            self.assertEqual(c['fp32']['exceeds_even_with_rounding'], key != '44')
            self.assertEqual(c['wmma_512']['exceeds_even_with_rounding'], key != '30')
            self.assertFalse(c['wmma']['exceeds_even_with_rounding'])

    def test_reject_inconsistent(self):
        original = t.read(t.RECORD)
        for mutate in [lambda d: d['log']['snapshots'][1]['status_low4'].reverse(),
                       lambda d: d['table_36']['active_masks'].__setitem__(0, 1),
                       lambda d: d['captures']['48'].update(distinct_smids=47)]:
            d = deepcopy(original)
            mutate(d)
            with self.assertRaises(ValueError):
                t.replay(d)
        with TemporaryDirectory() as temp:
            path = Path(temp)
            (path/'README.md').write_bytes(b'changed')
            with self.assertRaises(ValueError):
                t.extract(path)

    def test_rounding_boundary(self):
        # One SM at 1000 MHz has a 0.128 TFLOPS ceiling, which can round to 0.13.
        self.assertFalse(t.clock_test(1, 0.13, 1000, 128)['exceeds_even_with_rounding'])
        self.assertTrue(t.clock_test(1, 0.14, 1000, 128)['exceeds_even_with_rounding'])
        self.assertEqual(t.clock_test(30, 7.88, 1717, 128)['min_mhz'], 2052.083)

    def test_identifying_positions(self):
        s = {5: 62, 6: 62, 7: 62, 8: 63, 10: 63, 11: 63}
        for a, b in combinations([(5, 0), (6, 0), (7, 0)], 2):
            self.assertEqual(t.ada_losses(s, off=[a, b]), [1, 0, 0])
            self.assertEqual(t.ada_losses(s, off=[a]), [2, 33, 0])
            self.assertEqual(t.ada_losses(s, on=[b]), [1, 66, 528])
        self.assertEqual(t.ada_losses(s, off=[(5, 0), (7, 1)]), [0, 1, 0])
        self.assertEqual(t.ada_losses(s, off=[(5, 0), (6, 0), (7, 0)]), [0, 0, 0])
        with self.assertRaises(ValueError):
            t.ada_losses(s, off=[(9, 0)])
        with self.assertRaises(ValueError):
            t.ada_losses(s, off=[(5, 0)], on=[(5, 0)])

    def test_ada_measurements(self):
        historical = t.ada_counts()
        self.assertEqual(len(historical), 2)
        for case in historical.values():
            self.assertEqual(case['all_masks'], [3, 99, 528])
            self.assertEqual(case['two_short_groups'], [3, 84, 453])
            self.assertEqual(case['losses_by_new_opt_positions'],
                             [[1, 2, 0], [0, 66, 33], [0, 0, 528]])
        measured = t.measured_ada()
        for label, g in [('A', 8), ('C', 6)]:
            d = measured[label]
            self.assertEqual(d['group_mask_available'], label == 'C')
            self.assertEqual(d['became_active'], [(g, 0)])
            self.assertEqual(d['only_new_on'], 595)
            self.assertEqual(d['only_one_off'], 35)
            self.assertEqual(d['both_off'], [1, 0, 0])
