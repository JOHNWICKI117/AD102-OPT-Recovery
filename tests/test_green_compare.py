"""CPU-only cross-suite consistency checks. All modified data stays in memory."""

import unittest
from copy import deepcopy
from pathlib import Path

from tools.compare_green import compare, compare_files
from tools.replay_green import MODES, summarize

if __package__:
    from .test_green_68_fixture import synthetic_run
else:
    from test_green_68_fixture import synthetic_run


ORIGINAL = Path(__file__).resolve().parents[1] / "experiments" / "green-map.json"


def synthetic(groups=34):
    runs = {mode: synthetic_run(mode, groups) for mode in MODES}
    return dict(runs=runs, summary=summarize(runs), suite=dict(sm_attribute=groups * 2))


def rename(suite, sms=None, tpcs=None):
    """Apply a consistent renaming to every observation, including both controls."""
    data = deepcopy(suite)
    for run in data["runs"].values():
        for row in run["observations"]:
            if sms and "hist" in row:
                for item in row["hist"]:
                    item[0] = sms.get(item[0], item[0])
            if tpcs and "logical_mask" in row:
                lo, hi = row["logical_mask"]
                bits = lo | (hi << 32)
                mapped = sum(1 << tpcs.get(i, i) for i in range(64) if bits & (1 << i))
                row["logical_mask"] = [mapped & 0xffffffff, mapped >> 32]
    data["summary"] = summarize(data["runs"])
    return data


class CompareGreen(unittest.TestCase):
    def test_public_map_replays_from_disk(self):
        report = compare_files(ORIGINAL, ORIGINAL)
        self.assertEqual(report["map_relation"], "same_observed_map")
        self.assertEqual(report["logical_tpc_labels"]["shared_count"], 33)
        self.assertEqual(report["scheduled_sm_labels"]["shared_count"], 66)
        self.assertEqual(report["assignment_changes_by_shared_partition"], [])
        self.assertIsNone(report["scope"]["same_physical_board_across_suites"])

    def test_68_synthetic_delta_is_only_coverage(self):
        old, new = synthetic(33), synthetic()
        report = compare(old, new)
        self.assertEqual(report["map_relation"], "different_observed_counts")
        self.assertEqual(report["scheduled_sm_labels"]["delta"], 2)
        self.assertEqual(report["logical_tpc_labels"]["added"], [33])
        self.assertEqual(report["unordered_sm_pairs"]["added"], [[66, 67]])
        self.assertFalse(report["scope"]["confirmed_recovery"])
        self.assertIsNone(report["scope"]["physical_gpc_tpc"])
        self.assertIsNone(report["scope"]["same_physical_board_across_suites"])
        self.assertEqual(compare(new, old)["scheduled_sm_labels"]["delta"], -2)

    def test_equal_coverage_with_new_numeric_labels(self):
        old = synthetic()
        new = rename(old, sms={0: 200, 1: 201}, tpcs={33: 62})
        report = compare(old, new)
        self.assertEqual(report["map_relation"], "equal_counts_different_label_sets")
        self.assertEqual(report["logical_tpc_labels"]["added"], [62])
        self.assertEqual(report["logical_tpc_labels"]["removed"], [33])
        self.assertEqual(report["scheduled_sm_labels"]["delta"], 0)
        self.assertEqual(report["scheduled_sm_labels"]["removed"], [0, 1])
        self.assertEqual(report["scheduled_sm_labels"]["added"], [200, 201])

    def test_same_sm_pairs_with_swapped_logical_tpcs(self):
        old = synthetic()
        report = compare(old, rename(old, tpcs={32: 33, 33: 32}))
        self.assertEqual(report["map_relation"], "same_pairs_reassigned_to_logical_labels")
        self.assertEqual([r["logical_tpc"] for r in report["pair_changes_by_shared_tpc"]], [32, 33])
        self.assertEqual(len(report["tpc_changes_by_shared_pair"]), 2)
        self.assertEqual(report["partner_changes_by_shared_sm"], [])

    def test_same_labels_different_partners(self):
        old = synthetic()
        report = compare(old, rename(old, sms={1: 2, 2: 1}))
        self.assertEqual(report["map_relation"], "same_labels_different_pairings")
        self.assertEqual(report["unordered_sm_pairs"]["added"], [[0, 2], [1, 3]])
        self.assertEqual(report["unordered_sm_pairs"]["removed"], [[0, 1], [2, 3]])
        self.assertEqual(len(report["partner_changes_by_shared_sm"]), 4)
        self.assertEqual(len(report["pair_changes_by_shared_tpc"]), 2)
        self.assertEqual(report["tpc_changes_by_shared_pair"], [])

    def test_whole_assignments_changed_partition_only(self):
        old = synthetic()
        a, b = old["summary"]["rows"][:2]
        x, y = a["logical_tpc"], b["logical_tpc"]
        left, right = a["sm_ids"], b["sm_ids"]
        sms = dict(zip(left + right, right + left))
        report = compare(old, rename(old, sms, {x: y, y: x}))
        self.assertEqual(report["map_relation"], "partition_order_only")
        self.assertEqual(report["pair_changes_by_shared_tpc"], [])
        self.assertEqual(report["tpc_changes_by_shared_pair"], [])
        changed = report["assignment_changes_by_shared_partition"]
        self.assertEqual([r["partition"] for r in changed], [0, 1])

    def test_saved_summary_or_attribute_is_never_sufficient(self):
        original = synthetic()
        for field in ("summary", "suite", "runs"):
            with self.subTest(field=field):
                changed = deepcopy(original)
                if field == "summary":
                    changed["summary"]["confirmed_recovery"] = 0
                elif field == "suite":
                    changed["suite"]["sm_attribute"] = 66
                else:
                    changed["runs"]["reverse"]["observations"][4]["errors"] = 1
                with self.assertRaises(ValueError):
                    compare(original, changed)
                with self.assertRaises(ValueError):
                    compare(changed, original)


if __name__ == "__main__":
    unittest.main()
