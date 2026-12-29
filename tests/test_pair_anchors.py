"""Cross-check the abstract anchor bounds against the public A/C projections."""
from collections import Counter
import unittest

from tools import pair_anchors as a
from tools import pair_shift


class AnchorTests(unittest.TestCase):
    def test_each_physical_projection_reduces_to_same_worlds(self):
        expected = Counter({world: 12 for world in a.worlds().items()})
        self.assertEqual(len(expected), 144)
        for name, before, after in pair_shift.stages():
            left = pair_shift.assignments(before)
            right = pair_shift.assignments(after)
            seen = Counter()
            for old in left.values():
                survivors = sorted(old, key=old.get)
                for new in right.values():
                    added, = new.keys() - old.keys()
                    seen[tuple(new[i] for i in survivors), new[added]] += 1
            self.assertEqual(seen, expected, name)

    def test_three_deliberate_anchors(self):
        bounds = a.worst_cases(a.worlds())
        self.assertEqual(len(bounds), 64)
        self.assertEqual({rows for rows, n in bounds.items() if n == 1 and len(rows) <= 3},
                         {(0, 1, 2), (3, 4, 5)})
        self.assertEqual(bounds[0, 1, 3, 4], 2)
        self.assertEqual(bounds[3, 4], 4)

    def test_ambiguous_witness_and_every_extension(self):
        models = a.worlds()
        anchors = {q: q + 1 for q in range(33) if q % 6 in (0, 1, 3, 4)}
        self.assertEqual(len(anchors), 22)
        self.assertEqual(a.candidates(models, anchors), {0, 3})
        for q in set(range(33)) - anchors.keys():
            self.assertEqual(a.candidates(models, {**anchors, q: q + 1}), {0})
        self.assertEqual(a.replay()['arbitrary_sufficient'], 23)

    def test_survivors_and_contradictions(self):
        models = a.worlds()
        self.assertEqual(a.candidates(models, {5: 6}), {0})
        self.assertEqual(a.candidates(models, {5: 0}), set())
        self.assertEqual(a.candidates(models, {0: 1, 6: 8}), set())
        for invalid in ({-1: 2}, {33: 3}, {1: 34}, {False: 1}):
            with self.assertRaises(ValueError):
                a.candidates(models, invalid)

    def test_unknown_order(self):
        result = a.unordered()
        self.assertEqual(result['remaining'], (6, 5, 4, 3, 2, 1))
        # An adversary can place the growing row last. Each rejected row
        # costs one query. A fixed plan must cover every possible target.
        self.assertEqual(result['known'], 5)
        self.assertEqual(result['adaptive'], 2 + 5)
        self.assertEqual(result['fixed'], 3 * 5)
