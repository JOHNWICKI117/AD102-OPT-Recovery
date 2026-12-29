"""Independent checks for the two software partitions and the fixed forecasts."""
from collections import Counter
from itertools import permutations, product
import unittest

from tools import hopper_order as h
from tools.hopper_tables import project, dgna, die_scaling
from tools.scg_order import examples
from tools.tpc_rank import enabled


def simple_scg(caps, pes):
    """Independent full recount and packed comparison without state caching."""
    left = list(caps)
    out = []
    n = len(caps)

    def key(i):
        after = left.copy()
        after[i] -= 1
        if not any(after):
            return 0
        minimum = min((v << 9) // cap for v, cap in zip(after, caps))
        world = (sum(min(v, pes) for v in after) << 9) // (pes*n)
        mean = (sum(after) << 9) // n
        balance = 512 - sum(abs(512*v - mean) for v in after) // (n*max(after))
        return (minimum << 20) + (world << 10) + balance

    while any(left):
        g = max((i for i, value in enumerate(left) if value), key=key)
        out.append(g)
        left[g] -= 1
    return h.canonical(out)


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.groups = [[2*i+j for i in range(g, 66, 8) for j in range(2)] for g in range(8)]

    def test_coverage_and_label_invariance(self):
        self.assertEqual(project(self.groups[::-1]), '01234567'*8 + '01')
        self.groups[0][0] = 2
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            project(self.groups)
        self.groups[0].pop(0)
        with self.assertRaisesRegex(ValueError, 'missing'):
            project(self.groups)

    def test_split_pair(self):
        self.groups[0][0], self.groups[1][0] = 2, 0
        with self.assertRaisesRegex(ValueError, 'crosses'):
            project(self.groups)

    def test_table_layout(self):
        rows = ['row %d   ' % i + ', '.join(map(str, g)) + '.' for i, g in enumerate(self.groups)]
        self.assertEqual(dgna('\n'.join(rows)), project(self.groups))
        with self.assertRaises(ValueError):
            dgna('\n'.join(rows[1:]))

    def test_figure_layout(self):
        lines = []
        for a, b in zip(self.groups[::2], self.groups[1::2]):
            for start in (0, 1):
                cols = [a[start::2], b[start::2], [10]*8, [11]*8]
                lines.append('        '.join(' '.join(map(str, row)) for row in cols))
        self.assertEqual(die_scaling('\n'.join(lines)), project(self.groups))
        with self.assertRaises(ValueError):
            die_scaling('\n'.join(lines).replace('        ', ' ', 1))


class GroupTests(unittest.TestCase):
    def test_single_symbol_per_group(self):
        self.assertEqual(h.canonical(range(12)), '0123456789ab')
        self.assertEqual(h.canonical([44, 92, 44]), '010')
        with self.assertRaises(ValueError):
            h.canonical(range(17))

    def test_previous_profiles(self):
        for name, masks, t2p, pairs in examples():
            labels = h.canonical(g for g, k in pairs)
            self.assertEqual(len(labels), len(pairs), name)
            counts = [m.bit_count() for m in masks]
            pes = {len({t2p[i] for i in enabled(m)}) for m in masks}
            self.assertEqual(len(pes), 1)
            self.assertEqual(h.scg_groups(counts, pes.pop()), labels, name)
            self.assertFalse(h.primary_failures(labels), name)
            self.assertEqual(h.longest_fixed_prefix(labels), len(labels), name)

    def test_packed_score(self):
        for counts in ((8, 9, 8, 8, 8, 8, 8, 9), (6, 9, 8, 8, 8, 9, 9, 9),
                       (9, 8, 8, 9, 9, 9, 6, 8)):
            for p in range(1, 7):
                self.assertEqual(h.scg_groups(counts, p), simple_scg(counts, p))

    def test_prefix_against_all_fixed_priorities(self):
        for seq in product(range(3), repeat=6):
            for n in range(6, 0, -1):
                sizes = Counter(seq[:n])
                if any(tuple(g for r in range(n) for g in order if sizes[g] > r) == seq[:n]
                       for order in permutations(sizes)):
                    break
            self.assertEqual(h.longest_fixed_prefix(seq), n)
        with self.assertRaises(ValueError):
            h.longest_fixed_prefix([])

    def test_variable_tail(self):
        prefix = '01234567'*4 + '1234567'*4 + '67'
        totals = h.tail_check(prefix)
        self.assertEqual(sum(totals.values()), 4096)
        self.assertEqual(totals[(8,)*6+(9,)*2], 1)
        self.assertEqual(totals[(6, 8, 8, 8, 9, 9, 9, 9)], 10*12)
        self.assertEqual(h.longest_fixed_prefix(prefix+'0'), 62)
        self.assertEqual(h.longest_fixed_prefix(prefix+'6'), 63)

    def test_pinned_scores(self):
        result, joint = h.replay()
        self.assertEqual(joint, 127)
        for gpu, rate, cyclic, rotate, scg in [
                ('H100', 448, 372, (7, 370, 372), (28, 372, 384)),
                ('H200', 426, 366, (140, 328, 368), (280, 364, 392))]:
            r = result[gpu]
            self.assertEqual(r['scores']['longest'], (1, cyclic, cyclic))
            self.assertEqual(r['scores']['rotate'], rotate)
            self.assertEqual(r['scores']['scg_three'], scg)
            self.assertEqual(r['scores']['scg_uniform_1_to_6'], scg)
            self.assertEqual(r['failures'][0], (0, rate, 455))
            self.assertEqual(r['fixed_prefix'], 62)
