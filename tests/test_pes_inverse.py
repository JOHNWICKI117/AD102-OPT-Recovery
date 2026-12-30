"""Independent forward enumeration of ordered PES partitions and candidate thresholds."""
from collections import Counter, defaultdict
from itertools import permutations, product
import unittest

from tools import pes_inverse as inv


def scan(labels, last):
    """Enumerate every next u, score the surviving PES count directly and keep a tie."""
    n = len(labels)
    k_to_u = tuple(sorted(range(n), key=labels.__getitem__))
    left = set(range(n))
    visits = []
    while left:
        best = max(left, key=lambda u: (len({labels[t] for t in left if t != u}), u if last else -u))
        visits.append(k_to_u.index(best))
        left.remove(best)
    return tuple(visits), k_to_u


def all_forward(n, p, last):
    world = defaultdict(set)
    for labels in product(range(p), repeat=n):
        if len(set(labels)) != p:
            continue
        seq, u = scan(labels, last)
        sizes = tuple(labels.count(i) for i in range(p))
        world[seq].add((sizes, u))
    return world


class InverseTests(unittest.TestCase):
    def test_exhaustive_including_impossible_orders(self):
        # No two-member cap. All visits up to six members, including groups
        # with one PES, empty candidate sets, and both tie directions.
        for n in range(1, 7):
            for p in range(1, min(n, 3)+1):
                for last in (False, True):
                    expected = all_forward(n, p, last)
                    for order in permutations(range(n)):
                        sizes, choices = inv.inverse(order, p, last)
                        self.assertEqual({(sizes, v) for v in choices}, expected[order])
                        self.assertEqual(sizes is None, not choices)

    def test_full_replay(self):
        report = inv.evaluate()
        self.assertEqual((report['groups'], report['with_v'], report['allow_last']), (33, 15, 6))
        self.assertEqual(report['unique_u'], 0)
        counts = Counter()
        for name, pairs, rows in inv.archives():
            # Choose the opposite extremal witness in each group and keep
            # the global visits fixed, independently of the archived v.
            choices = [[inv.member_masks(sizes, options[i]) for _, _, sizes, options, _ in rows]
                       for i in (0, -1)]
            for masks in choices:
                self.assertEqual(inv.forward(masks), pairs)
            for order, p, sizes, us, v in rows:
                if v is not None:
                    self.assertIn(v, us)
                    counts[order] += len(v)
        self.assertEqual(sum(counts.values()), 67)
        self.assertFalse(report['confirmed_recovery'])
        self.assertIsNone(report['physical_gpc_numbers'])

    def test_projected_counts_and_reported_virtual_masks(self):
        unique = {}
        for _, _, rows in inv.archives():
            for order, p, sizes, us, v in rows:
                if v is None:
                    continue
                key = ''.join(map(str, order))
                row = sizes, len(us), inv.member_masks(sizes, v)
                self.assertEqual(unique.setdefault(key, row), row)
        self.assertEqual(unique, {
            '13024': ((1, 2, 2), 5, (1, 10, 20)),
            '024135': ((2, 2, 2), 5, (9, 18, 36)),
            '102': ((1, 2), 2, (1, 6)),
            '0213': ((2, 2), 2, (5, 10)),
            '0231': ((2, 1, 1), 3, (9, 2, 4)),
            '02413': ((2, 2, 1), 5, (9, 18, 4))})

    def test_equal_virtual_values_can_mean_different_masks(self):
        v = (0, 3, 1, 2, 4)
        a = inv.query((0, 3, 2, 1, 4), 3, v)
        b = inv.query((0, 2, 3, 1, 4), 3, v)
        self.assertEqual(a['sizes'], (2, 1, 2))
        self.assertEqual(b['sizes'], (2, 2, 1))
        self.assertEqual(a['solutions'][0]['pes_masks'], (9, 2, 20))
        self.assertEqual(b['solutions'][0]['pes_masks'], (9, 6, 16))
        self.assertFalse(inv.query((0, 3, 2, 1, 4), 3, tuple(range(5)))['compatible'])

    def test_mixed_profile(self):
        groups = []
        for last in (False, True):
            visits = []
            for labels in product(range(3), repeat=5):
                if tuple(labels.count(i) for i in range(3)) == (2, 1, 2):
                    visits.append(scan(labels, last)[0])
            self.assertEqual((len(visits), len(set(visits))), (30, 12))
            self.assertTrue(all(sorted(seq[:2]) == ([1, 4] if last else [0, 3]) for seq in visits))
            groups.append(set(visits))
        self.assertFalse(groups[0] & groups[1])
        self.assertEqual(inv.profile_test(), ['longest'])

    def test_patent_numerical_examples_are_not_scheduling_orders(self):
        # US 2023/0288471 A1, Tables I and II. Derive internal masks from
        # three consecutive physical slots per PES, then evaluate the rank.
        for bits, virtual, masks in [
            ((0, 1, 2, 4, 5, 7, 8), (0, 3, 6, 1, 4, 2, 5), (0x49, 0x12, 0x24)),
            ((0, 1, 2, 3, 4, 5, 8), (0, 3, 5, 1, 4, 6, 2), (0x29, 0x52, 0x04))]:
            rebuilt = tuple(sum(1 << u for bit, u in zip(bits, virtual) if bit//3 == j)
                            for j in range(3))
            self.assertEqual(rebuilt, masks)
            self.assertEqual(inv.nonpes(masks), tuple(virtual.index(k) for k in range(7)))

    def test_possible_local_triples(self):
        report = inv.evaluate()
        self.assertEqual(report['local_map_and_gap_counts'], [(90, 96), (30, 36), (2, 15), (1, 8)])
        expected = {t for t in product(range(6), repeat=3) if len(set(t)) <= 2}
        self.assertEqual(inv.missing_bits(inv.common_maps({63: (2, 2, 2)}), (1, 2, 2)), expected)
        self.assertEqual(inv.missing_bits(report['maps'], (1, 2, 2)),
                         set(product((0, 1), repeat=3)) | set(product((0, 3), repeat=3)))
        # An additional hypothetical omission at bit 3 can distinguish the
        # two assignments. This equation is not taken from a measured table.
        self.assertEqual(inv.common_maps({63:(2, 2, 2), 62:(1, 2, 2), 27:(2, 1, 1),
                                          31:(2, 2, 1), 15:(2, 2), 55:(2, 1, 2)}),
                         [(0, 0, 1, 1, 2, 2)])

    def test_bad_inputs_and_terminal_contradictions(self):
        for masks in ((), (0, 1), (3, 1), (1, 4), (2, 4), (512,)):
            with self.assertRaises(ValueError):
                inv.nonpes(masks)
        for ks, p in [((0, 1), 0), ((1, 2), 1), ((0, 0), 1), ((0, False), 1), ((0,), 2)]:
            with self.assertRaises(ValueError):
                inv.inverse(ks, p)
        self.assertEqual(inv.inverse((3, 0, 1, 2), 2), (None, ()))
        # Correct final member, but earlier members of that PES are reversed.
        self.assertEqual(inv.inverse((1, 0, 2), 1), (None, ()))
        self.assertIsNone(inv.inverse((0, 2, 4, 1, 3, 5), 3, last=True)[0])
