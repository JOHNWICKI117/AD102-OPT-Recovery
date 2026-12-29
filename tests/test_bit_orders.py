"""Independent checks of shared local-label and visitation permutations."""
from itertools import combinations, permutations
import unittest

from tools import bit_orders as b
from tools.scg_order import models


class BitOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = list(b.samples())
        cls.seq = b.constraints(cls.records)
        cls.fits = list(b.solutions(cls.seq))

    def test_cartesian_search(self):
        # Start from U and enumerate all L, without solving U from the full row.
        orders = list(permutations(range(6)))
        hits = []
        for u in orders:
            for l in orders:
                if tuple(map(l.index, u)) != self.seq[63]:
                    continue
                for mask, seq in self.seq.items():
                    ranks = {bit: k for k, bit in enumerate(x for x in l if mask & (1 << x))}
                    if tuple(ranks[bit] for bit in u if bit in ranks) != seq:
                        break
                else:
                    hits.append((l, u))
        self.assertEqual(sorted(hits), self.fits)
        self.assertEqual(len(hits), 2)
        self.assertFalse(any(l == b.BITS for l, _ in hits))

    def test_ga106_deletion_and_outer_order(self):
        self.assertEqual(self.seq[31], (0, 2, 4, 1, 3))
        self.assertEqual(self.seq[27], (0, 2, 3, 1))
        _, masks, pairs, _, _ = self.records[-1]
        for l, u in self.fits:
            self.assertEqual(l[:5].index(2), 3)
            self.assertEqual(b.interleave(masks, l, u, 'rotate'), pairs)
            plane = b.interleave(masks, l, u, 'plane')
            self.assertEqual((plane[0][0], pairs[0][0]), (0, 1))
            self.assertEqual(sum(x != y for x, y in zip(plane, pairs)), 12)

    def test_virtual_needs_separate_assumptions(self):
        # A single fixed virtual priority would agree with U on a full row.
        # Deleting one physical member cannot then produce a descending step.
        _, _, pairs, _, v = self.records[0]
        self.assertEqual([x for (g, k), x in zip(pairs, v) if g == 1], list(range(6)))
        self.assertEqual([x for (g, k), x in zip(pairs, v) if g == 0], [1, 2, 0, 3, 4])
        errors = [[b.virtual_errors(row, l, members) for row in self.records]
                  for l, _ in self.fits for members in (l, b.BITS)]
        self.assertEqual(errors, [[0, 0, 0, None, None, 0], [8, 10, 6, None, None, 4],
                                  [8, 10, 6, None, None, 6], [12, 15, 9, None, None, 8]])

    def test_minimum_probes(self):
        four = b.replay()['four_way']
        self.assertEqual(four, {
            '0x1d': (['0132', '0312', '1302', '1032'], [(0, 1), (0, 2), (1, 2)]),
            '0x37': (['03124', '01324', '02314', '03214'], [(1, 2), (1, 3), (2, 3)])})
        for seqs, choices in four.values():
            self.assertTrue(all(len(set(column)) < 4 for column in zip(*seqs)))
            for i, j in choices:
                self.assertEqual(len({(s[i], s[j]) for s in seqs}), 4)

    def test_unlabeled_short_rows(self):
        # Both short GPCs are observed but their physical order is unknown.
        for masks, expected in [((55, 59), 4), ((62, 59), 2), ((62, 62), 1)]:
            observations = zip(*(b.signatures(mask, self.fits) for mask in masks))
            self.assertEqual(len({tuple(sorted(x)) for x in observations}), expected)

    def test_third_visit_after_conditional_virtual_filter(self):
        rows = [b.signatures(m, self.fits) for m in (0x37, 0x3b)]
        third = [sorted(r[i][2] for r in rows) for i in range(4)]
        self.assertEqual(third, [[1, 3], [3, 3], [3, 3], [2, 2]])
        self.assertEqual(len({tuple(third[i]) for i in (0, 2, 3)}), 3)

    def test_single_global_pair_without_slot_binding(self):
        cases = b.profiles(self.fits)
        grids = cases['8156510705']
        self.assertEqual(b.minimum_global(grids), [(20, 21)])
        expected = {(2, 3): 'fixed-1', (1, 2): 'fixed-2', (2, 2): 'rotate', (3, 3): 'longest'}
        for a in range(6):
            for c in range(6):
                value = expected.get(tuple(sorted((a, c))))
                self.assertEqual(b.match(grids, {20:a, 21:c}), [value] if value else [])
        self.assertEqual(b.match(grids, {20:3, 21:2, 31:3}), [])
        self.assertEqual(b.match(grids, {20:3, 21:2, 31:1}), ['fixed-1'])
        self.assertEqual(b.minimum_global(cases['8174393917']), [])
        self.assertEqual(b.minimum_global(cases['8159115112']), [])
        with self.assertRaises(ValueError):
            b.match(grids, {20:True})

    def test_local_gap_family(self):
        self.assertEqual(b.replay()['gaps_for_13024'], [[0], [0], [0, 1], [0, 1]])

    def test_independent_global_probes_and_scg(self):
        grids = b.profiles(self.fits)['8156510705']
        def unique(qs):
            seen = {}
            for m, variants in enumerate(grids):
                for seq in variants:
                    obs = tuple(seq[i] for i in qs)
                    if seen.setdefault(obs, m) != m:
                        return False
            return True
        self.assertFalse(any(unique([i]) for i in range(64)))
        self.assertEqual([q for q in combinations(range(64), 2) if unique(q)], [(20, 21)])
        for short in [(55, 59), (59, 55), (62, 59), (59, 62), (62, 62)]:
            forecast = models([*short] + [63]*9)
            self.assertEqual(forecast['virtual'], forecast['longest'])
            if set(short) == {55, 59}:
                for j, policy in enumerate(('rotate', 'longest'), start=2):
                    self.assertIn(tuple(k for g, k in forecast[policy]), grids[j])
