"""Offline checks of lane controls, scheduling order and independent group evidence."""
from collections import Counter
import hashlib
import itertools
import json
import struct
import unittest

from tools.replay_affinity import OUT, derive, replay, unpack_run


def digest(data):
    return hashlib.sha256(data).hexdigest()


def replace_label(run, sm, new):
    """Change every lane on one SM and rehash, leaving the SM schedule intact."""
    _, raw = unpack_run(run, 66)
    row = next(row for row in run["rows"] if row[0] == sm)
    row[2] = [new]
    for block, scheduled in enumerate(bytes.fromhex(run["sm_by_block_hex"])):
        if scheduled == sm:
            for lane in range(32):
                struct.pack_into("<I", raw, (32*block + lane)*16 + 8, new)
    run["sha256"] = digest(raw)


class AffinityReplay(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(OUT.read_bytes())
        self.runs = self.data["runs"]

    def test_five_rounds_and_all_output_bytes(self):
        summary = replay(self.data)
        self.assertEqual([(r["mode"], r["blocks"]) for r in self.runs], [
            ("lane", 2048), ("affinity", 2048), ("affinity", 4096),
            ("affinity", 3072), ("lane", 4096)])
        self.assertEqual(summary["affinity_threads"], 294912)
        self.assertEqual(summary["control_threads"], 196608)
        self.assertEqual(summary["reconstructed_bytes"], 7864320)
        self.assertEqual(summary["sm_count"], 66)
        self.assertEqual(summary["empirical_formula_mismatches"], 0)
        self.assertEqual(summary["sm_clock_disagreements"], 0)
        self.assertTrue(summary["contiguous_tpc_sequence"])
        self.assertIsNone(summary["physical_gpc_numbers"])
        self.assertIs(summary["confirmed_recovery"], False)
        self.assertEqual(len({r["sha256"] for r in self.runs}), 5)
        for run in self.runs:
            blocks = bytes.fromhex(run["sm_by_block_hex"])
            self.assertEqual(Counter(blocks), {sm: n for sm, n, _ in run["rows"]})
            self.assertEqual(set(blocks), set(range(66)))
            labels, raw = unpack_run(run, 66)
            self.assertEqual(digest(raw), run["sha256"])
            self.assertEqual(len(raw), 512 * run["blocks"])
            if run["mode"] == "affinity":
                self.assertEqual(labels, {sm: (sm//2 + 3) % 6 for sm in range(66)})

    def test_lane_controls_reproduce_every_lane_on_every_block(self):
        for run in (self.runs[0], self.runs[-1]):
            labels, raw = unpack_run(run, 66)
            self.assertEqual(set(labels.values()), {None})
            scheduled = bytes.fromhex(run["sm_by_block_hex"])
            for i, record in enumerate(struct.iter_unpack("<4I", raw)):
                block, lane = divmod(i, 32)
                self.assertEqual(record, (i, scheduled[block], lane, scheduled[block]))
            run["rows"][0][2] = [0]
            with self.assertRaisesRegex(ValueError, "labels in control"):
                unpack_run(run, 66)

    def test_same_histogram_different_block_order_changes_digest(self):
        run = self.runs[1]
        blocks = bytearray.fromhex(run["sm_by_block_hex"])
        before = Counter(blocks)
        j = next(i for i, sm in enumerate(blocks) if sm != blocks[0])
        blocks[0], blocks[j] = blocks[j], blocks[0]
        self.assertEqual(Counter(blocks), before)
        run["sm_by_block_hex"] = blocks.hex()
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            unpack_run(run, 66)

    def test_hidden_single_lane_change_invalidates_full_digest(self):
        # A recorder using only lane zero would miss this changed label.
        run = self.runs[2]
        _, raw = unpack_run(run, 66)
        raw[31*16 + 8] ^= 1
        run["sha256"] = digest(raw)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            unpack_run(run, 66)

    def test_rehashed_single_round_drift_rejected(self):
        replace_label(self.runs[2], 0, 4)
        self.assertEqual(unpack_run(self.runs[2], 66)[0][0], 4)
        with self.assertRaisesRegex(ValueError, "affinity changed"):
            derive(self.data)

    def test_consistent_drift_across_all_rounds_conflicts_with_clock_groups(self):
        for run in self.runs[1:4]:
            replace_label(run, 0, 4)
        with self.assertRaisesRegex(ValueError, "clock disagreement"):
            derive(self.data)

    def test_partial_coverage_bad_labels_and_wrong_schedule(self):
        run = self.runs[3]
        for bad in ([], [False], [-1], [0xffffffff], [2, 3]):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "unstable affinity"):
                unpack_run(dict(run, rows=[[0, 1, bad]]), 66)
        with self.assertRaisesRegex(ValueError, "coverage"):
            unpack_run(dict(run, rows=run["rows"][:-1]), 66)
        with self.assertRaisesRegex(ValueError, "bad block stream"):
            unpack_run(dict(run, sm_by_block_hex=run["sm_by_block_hex"][:-2]), 66)
        self.runs[0], self.runs[1] = self.runs[1], self.runs[0]
        with self.assertRaisesRegex(ValueError, "schedule mismatch"):
            derive(self.data)

    def test_clock_overlap_for_every_pair_in_all_24_runs(self):
        # Independently test direct interval intersections without a clustering algorithm.
        labels, _ = unpack_run(self.runs[1], 66)
        profiles = json.loads((OUT.parent / "clock-groups.json").read_bytes())["profiles"]
        pairs = 0
        for profile in profiles:
            for timing in profile["runs"]:
                self.assertEqual({r[0] for r in timing}, set(labels))
                for a, b in itertools.combinations(timing, 2):
                    overlap = max(a[4], b[4]) < min(a[5], b[5])
                    self.assertEqual(overlap, labels[a[0]] == labels[b[0]])
                    pairs += 1
        self.assertEqual(pairs, 24*2145)

    def test_both_cupti_singleton_maps_from_context_ids(self):
        labels, _ = unpack_run(self.runs[1], 66)
        groups = self.data["summary"]["groups"]
        self.assertEqual([g["clock_group"] for g in groups], [3, 4, 5, 0, 1, 2])
        self.assertEqual([len(g["sm_ids"]) for g in groups], [10, 10, 10, 12, 12, 12])
        expected = {t: g["affinity"] for g in groups for t in g["logical_tpcs"]}
        self.assertEqual(sorted(expected), list(range(33)))
        for name in ("green-map", "green-repeat"):
            suite = json.loads((OUT.parent / (name + ".json")).read_bytes())
            for mode in ("trace", "reverse"):
                with self.subTest(suite=name, mode=mode):
                    rows = suite["runs"][mode]["observations"]
                    masks = {r["activity"]: sum(w << (32*k) for k, w in enumerate(r["logical_mask"]))
                             for r in rows if "activity" in r}
                    measured = {}
                    for row in rows:
                        if row.get("partition", -1) < 0:
                            continue
                        mask = masks.pop(row["context"])
                        self.assertEqual(mask.bit_count(), 1)
                        first, second = [s for s, count in row["hist"] if count > 0]
                        self.assertEqual(labels[first], labels[second])
                        measured[mask.bit_length() - 1] = labels[first]
                    self.assertFalse(masks)
                    self.assertEqual(measured, expected)

    def test_summary_cannot_reassign_logical_labels_or_assert_physical_ids(self):
        groups = self.data["summary"]["groups"]
        first, second = (g["logical_tpcs"] for g in groups[:2])
        first[0], second[0] = second[0], first[0]
        with self.assertRaisesRegex(ValueError, "summary mismatch"):
            replay(self.data)
        first[0], second[0] = second[0], first[0]
        self.data["summary"]["physical_gpc_numbers"] = list(range(6))
        with self.assertRaisesRegex(ValueError, "summary mismatch"):
            replay(self.data)


if __name__ == "__main__":
    unittest.main()
