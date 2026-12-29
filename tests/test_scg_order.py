"""Numerical and independent combinatorial checks for the offline SCG comparison."""
from collections import Counter
from itertools import combinations, product
import unittest

from tools.scg_order import (PROBE, SCANS, anomalies, examples, forecasts, identify,
                             models, partition, prospective, replay, scg, score, survey)


def slow(masks, scan):
    """Recount every set from scratch, using the packed integer for comparison."""
    labels = {(g, k): (g, bit // 2)
              for g, m in enumerate(masks)
              for k, bit in enumerate(i for i in range(6) if m & (1 << i))}
    n = len(masks)
    total = len(set(labels.values()))
    queue = list(labels)
    if scan == 'virtual':
        queue.sort(key=lambda i: (i[0], sum(labels[j] == labels[i] and j < i for j in labels), i))
    if scan == 'last':
        queue.reverse()

    def value(skip):
        rest = set(queue) - {skip}
        if not rest:
            return 0
        counts = Counter(g for g, _ in rest)
        rate = min(512 * counts[i] // m.bit_count() for i, m in enumerate(masks))
        pes = len({labels[x] for x in rest})
        mean = (len(rest) << 9) // n
        dev = sum(abs((counts[i] << 9) - mean) for i in range(n))
        return ((rate << 20) | ((512 * pes // total) << 10) |
                (512 - dev // (n * max(counts.values()))))

    out = []
    while queue:
        top = max(queue, key=value)
        out.append(list(top))
        queue.remove(top)
    return out


class ScoreTests(unittest.TestCase):
    def test_fields_and_truncation(self):
        self.assertEqual(score([5, 6], [4, 6], 6, 6), (409, 512, 427))
        self.assertEqual(score([4, 5, 5], [4, 4, 5], 8, 9), (409, 455, 467))
        self.assertEqual(score([5], [0], 0, 3), (0, 0, 0))

    def test_against_packed_score(self):
        for masks in ([27, 31, 31], [55, 59] + [63]*9, [62]*3 + [63]*3,
                      *(m for _, m in prospective())):
            for mode in SCANS:
                self.assertEqual(scg(masks, scan=mode)[0], slow(masks, mode))

    def test_invalid(self):
        for m in ([], [0], [64], [True], [1]*13):
            with self.assertRaises(ValueError):
                scg(m)
        with self.assertRaises(ValueError):
            scg([1], scan='unknown')
        with self.assertRaises(ValueError):
            scg([1], t2p=(0, 1, 2, 3))

    def test_terminal_invariant_even_if_pes_membership_is_wrong(self):
        for n in range(1, 7):
            for p in product(range(3), repeat=n):
                mapping = p + (0,)*(6-n)
                for mode, end in [('first', n-1), ('last', 0)]:
                    predicted, _ = scg([(1 << n)-1], mapping, mode)
                    self.assertEqual(predicted[-1], [0, end])

    def test_virtual_local_order(self):
        # Intervening selections in another group cannot change the local
        # priority between two members of this group.
        for m in range(1, 64):
            predictions = models([m, 63])
            local = {k: [j for g, j in v if g == 0] for k, v in predictions.items()}
            self.assertEqual(local['virtual'], local['longest'])
            self.assertEqual(local['first'][-1], m.bit_count()-1)
            self.assertEqual(local['last'][-1], 0)

    def test_4090_alternatives(self):
        for m in (55, 59):
            orders = models([m, 62] + [63]*9)
            short = {k: [i for g, i in v if g == 0] for k, v in orders.items()}
            self.assertEqual(short, dict(rotate=[0, 2, 3, 1, 4], longest=[0, 3, 2, 1, 4],
                                         first=[0, 3, 1, 2, 4], last=[4, 1, 3, 2, 0],
                                         virtual=[0, 3, 2, 1, 4]))
            self.assertEqual(orders['virtual'], orders['longest'])
            self.assertEqual(scg([m, 62]+[63]*9)[1].count(1), 1)

    def test_examples(self):
        out = replay()
        self.assertEqual(sum(r['total'] for n, r in out.items() if n != 'local-proxy'), 172)
        self.assertEqual(out['GA106']['scores']['first']['pair_errors'], list(range(5, 14)))
        for name, masks, t2p, obs in examples():
            self.assertEqual(anomalies(obs), {0: 1, 1: 3, 2: 3} if name == 'GA106' else {})
            self.assertFalse(out[name]['scores']['virtual']['pair_errors'])
            self.assertEqual(len(out[name]['scores']['last']['pair_errors']), len(obs))
            self.assertEqual(out[name]['scores']['first']['group_errors'], 0)


class ProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = forecasts()

    def test_relabel_and_unknown(self):
        self.assertEqual(identify([21, 9, 21, 21], self.rows), [('8160966353', 'rotate')])
        self.assertEqual(identify([2, 2, 2, 2], self.rows), [])
        for labels in ([1, 2, 3], [3, 4, -1, 0], [0, 1, 2, True]):
            with self.assertRaises(ValueError):
                identify(labels, self.rows)

    def test_full_order_requires_all_rows(self):
        for key, seq in self.rows.items():
            self.assertEqual(identify([27-x for x in seq], self.rows), [key])
            labels = [seq[i] for i in PROBE]
            self.assertEqual(identify(labels, self.rows), [key])
            self.assertEqual(identify([100] + list(seq[1:]), self.rows), [])

    def test_width_and_tie(self):
        a, b = list(prospective())
        self.assertEqual(a[1], [15, 62, 59] + [63]*4)
        self.assertEqual(b[1], [11, 62] + [63]*5)
        for m, order in models([15, 59, 62]+[63]*4).items():
            self.assertEqual(tuple(g for g, k in order),
                             self.rows['8160966353', m if m != 'first' else 'virtual'])

    def test_minimum_and_independent_count(self):
        core, extended = survey(self.rows)
        self.assertEqual((len(core), len(extended)), (14, 5))
        self.assertIn(PROBE, extended)
        # Independent check via direct label normalisation on the same records.
        seqs = [v for (tag, key), v in self.rows.items() if key != 'last']
        seqs += [v for (tag, key), v in self.rows.items() if key == 'last']
        for qs in combinations(range(38), 4):
            signatures = [partition(s[i] for i in qs) for s in seqs]
            self.assertEqual(len(set(signatures[:6])) == 6, qs in core)
            self.assertEqual(len(set(signatures)) == 8, qs in extended)
        self.assertEqual(len({partition(s) for s in product(range(3), repeat=3)}), 5)
