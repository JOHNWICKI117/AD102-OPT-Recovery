"""Forward checks independent of the skyline inverse."""
from collections import Counter
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools import skyline as s


def sweep(order, counts, grouped=False):
    left = list(counts)
    seq = []
    while sum(left):
        for g in order:
            if left[g]:
                n = left[g] if grouped else 1
                seq.extend([g]*n)
                left[g] -= n
    return tuple(seq)


def all_forward(n):
    """Enumerate all independent priorities, including leading empty main groups."""
    orders = list(permutations(range(n)))
    answers = set()
    for counts in product(range(1, 4), repeat=n):
        if sum(counts) > 6:
            continue
        for heights in product(*(range(1+c) for c in counts)):
            rest = [c-h for c, h in zip(counts, heights)]
            for first in orders:
                main = sweep(first, heights)
                ascending = list(first) == sorted(first, key=heights.__getitem__)
                sorted_totals = list(first) == sorted(first, key=counts.__getitem__)
                for last in orders:
                    for grouped in (True, False):
                        seq = main + sweep(last, rest, grouped)
                        key = (seq, len(main), grouped)
                        answers.add(('free', key))
                        if ascending and first == last:
                            answers.add(('shared', key))
                            if sorted_totals:
                                answers.add(('sorted', key))
    return answers


class TestSkyline(unittest.TestCase):
    def test_exhaustive_inverse(self):
        for n in range(1, 4):
            matches = set()
            for size in range(n, 7):
                for seq in product(range(n), repeat=size):
                    if len(set(seq)) != n or max(Counter(seq).values()) > 3:
                        continue
                    for policy in ('free', 'sorted', 'shared'):
                        for grouped in (True, False):
                            for cut in s.cuts(seq, policy, grouped):
                                matches.add((policy, (seq, cut, grouped)))
            self.assertEqual(matches, all_forward(n))

    def test_two_profiles(self):
        for counts, mask, tail in [([3, 3, 4], 4, (0, 2, 5)), ([2, 4, 4], 64, (1, 3, 9))]:
            d = s.gb10b(counts)
            self.assertEqual(d['singleton_mask'], mask)
            self.assertEqual(d['heights'], [2, 3, 4])
            self.assertEqual(d['rows'][-1], tail)
            self.assertEqual(''.join(str(x[0]) for x in d['rows'][:-1]), '012012122')
            self.assertEqual(s.gb10b(counts, True)['singleton_mask'], 0)

    def test_order_and_limits(self):
        d = s.gb10b([4, 3, 3])
        self.assertEqual(d['sorted_groups'], [1, 2, 0])
        self.assertEqual(d['singleton_mask'], 0)
        self.assertEqual(d['rows'][-1], (0, 3, 2))
        for counts in ([4, 4, 2], [4, 2, 4], [3, 4, 3], [4, 4, 4]):
            self.assertEqual(s.gb10b(counts)['singleton_mask'], 0)
        for counts in ([0, 4, 4], [5, 1, 4], [2, 2, 3, 3], [True, 2, 2]):
            with self.assertRaises(ValueError):
                s.gb10b(counts)

    def test_hopper(self):
        r = s.replay()['hopper']
        self.assertEqual(r['H100']['cuts']['free']['rounds'], [60, 61, 62])
        self.assertEqual(r['H200']['cuts']['sorted'], dict(rounds=[], grouped=[]))
        self.assertEqual(r['H200']['cuts']['free'], dict(rounds=[], grouped=[60, 61, 62]))
        self.assertEqual(r['H100']['sensitivity']['totals']['completions'], 1)
        self.assertEqual(r['H200']['sensitivity']['totals'], {
            'completions': 120, 'sorted_rounds': 1, 'sorted_grouped': 1, 'sorted_both': 0,
            'shared_rounds': 10, 'shared_grouped': 10, 'shared_both': 0,
            'free_rounds': 60, 'free_grouped': 60, 'free_both': 20})
        prefix = s.read(s.OBSERVED)['H200']['membership'][:62]
        self.assertIsNotNone(s.layout(prefix+'0045', 62, 'sorted', True))
        self.assertIsNone(s.layout(prefix+'0015', 62, 'shared'))

    def test_restart(self):
        rest = dict(enumerate([2, 1, 0, 0, 0, 1, 0, 0]))
        self.assertEqual(s.restarted_tail(range(8), rest, 4), (0, 1, 5, 0))
        self.assertEqual(s.restarted_tail(range(8), rest, 1), (0, 0, 1, 5))

    def test_controls(self):
        d = s.controls()
        self.assertEqual(sum(len(x['virtual_errors'] or []) for x in d.values()), 7)
        self.assertEqual({k for k, v in d.items() if v['residual'] > 32}, {'AD102', 'GA102'})
        _, seq, _ = list(s.earlier())[-1]
        w = s.layout(seq, 3)
        self.assertEqual(w['priority'], tuple('345012'))
        self.assertEqual(w['residual'], [5]*6)

    def test_pcie(self):
        # Generate a synthetic column packing from the normalized assignment.
        rows = []
        for left, right in [('0', '1'), ('4', '2'), ('5', '3'), ('6', '-')]:
            for parity in range(2):
                values = [2*q+parity for g in (left, right) for q, group in enumerate(s.PCIE) if g == group]
                rows.append(' '.join(map(str, values)))
        page = '\n'.join(rows + ['Figure 17. Physical SM layout on an H100 PCIe.'])
        self.assertEqual(s.pcie(page), s.PCIE)
        self.assertEqual(s.layout(s.PCIE, 55)['residual'], [1, 0, 0, 0, 0, 0, 1])
        self.assertEqual(s.cuts(s.PCIE, 'free'), list(range(49, 56)))
        for bad in (page.replace('110', '108'), page.replace('111', '115'), page[2:], page*2):
            with self.assertRaises(ValueError):
                s.pcie(bad)
        with TemporaryDirectory() as directory:
            pdf = Path(directory)/'invalid.pdf'
            pdf.write_bytes(b'wrong source')
            with self.assertRaises(ValueError):
                s.verify_pcie(pdf)
