"""Synthetic interval controls and a read-only replay of the published timing extract."""

import json
import unittest
from pathlib import Path

from tools.replay_clocks import classify, replay


def sample(*spans):
    """Provide distinct block IDs and a strictly positive global intersection."""
    return [[i, 200 + i, 10 + i, 100 + i, start, end]
            for i, (start, end) in enumerate(spans)]


class ClockClassification(unittest.TestCase):
    def test_three_unequal_groups_are_sorted_by_sm_not_cycle_or_row(self):
        # The chronological order of the cycle ranges is B, C, A.
        rows = sample((202, 210), (0, 20), (85, 111),
                      (16, 28), (103, 109), (101, 110),
                      (201, 203), (18, 32), (90, 106))
        expected = [[0, 6], [1, 3, 7], [2, 4, 5, 8]]
        for order in (rows, rows[::-1], rows[::2] + rows[1::2]):
            self.assertEqual(classify(order)["groups"], expected)

    def test_nested_and_identical_intervals_one_tick_of_overlap(self):
        rows = sample((0, 30), (42, 46), (16, 17), (16, 17), (45, 50))
        self.assertEqual(classify(rows)["groups"], [[0, 2, 3], [1, 4]])

    def test_chained_clock_overlap_has_no_common_interior(self):
        rows = sample((0, 8), (6, 12), (11, 18))
        for order in (rows, rows[::-1]):
            with self.assertRaises(ValueError):
                classify(order)

    def test_clock_endpoints_touching_rejected(self):
        for spans in [((0, 10), (10, 20)), ((0, 10), (5, 15), (10, 20))]:
            with self.subTest(spans=spans), self.assertRaises(ValueError):
                classify(sample(*spans))

    def test_global_intersection_must_span_all_groups(self):
        for start in (20, 21):
            rows = sample((0, 20), (1, 30), (40, 50), (41, 52))
            rows[0][2:4] = [10, 20]
            rows[3][2:4] = [start, 40]
            with self.subTest(start=start), self.assertRaises(ValueError):
                classify(rows)

    def test_duplicate_sm_or_duplicate_block_rejected(self):
        for column in (0, 1):
            rows = sample((0, 2), (1, 4))
            rows[1][column] = rows[0][column]
            with self.subTest(column=column), self.assertRaises(ValueError):
                classify(rows)

    def test_bad_intervals_and_non_integer_or_negative_fields(self):
        for col, value in ((3, 10), (3, 9), (5, 2), (5, 1),
                           (0, True), (1, 0.5), (2, -1), (4, -1)):
            rows = sample((2, 30), (15, 50))
            rows[0][col] = value
            with self.subTest(column=col, value=value), self.assertRaises(ValueError):
                classify(rows)


class ClockReplay(unittest.TestCase):
    def test_published_extract(self):
        path = Path(__file__).resolve().parents[1] / "experiments" / "clock-groups.json"
        data = json.loads(path.read_bytes())
        summary = replay(data)
        self.assertEqual(summary["launches"], 24)
        self.assertEqual(summary["moduli"], [6])
        groups = summary["groups"]
        self.assertEqual(sorted(map(len, groups)), [10, 10, 10, 12, 12, 12])
        self.assertEqual(sorted(sm for group in groups for sm in group), list(range(66)))


if __name__ == "__main__":
    unittest.main()
