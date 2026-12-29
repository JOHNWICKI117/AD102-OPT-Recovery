"""In-memory synthetic observations only. No GPU, captures, or output files."""

import unittest

from tools.replay_green import analyze_run, summarize


def synthetic_run(mode, groups=34):
    n = 2 * groups
    rows = [
        dict(cc=89, sm=n),
        dict(sm_count=n, min_sm=2, alignment=2),
        dict(count=groups),
        dict(split=groups, sm_each=2, alignment_each=2),
    ]
    pairs = {}
    logical = {}
    codes = {}
    for p in range(groups):
        q = (13 * p + 7) % groups
        pairs[p] = [2 * q, 2 * q + 1]
        logical[p] = (7 * p + 2) % groups
        codes[p] = 1 + (17 * p + 5) % 63

    def launch(part, ids, context=0, seed=0):
        threads = 8192 if 0 <= part < groups else 65536
        quotient, remainder = divmod(threads, len(ids))
        hist = [[sm, quotient + (i < remainder)] for i, sm in enumerate(ids)]
        rows.append(dict(partition=part, context=context, seed=seed, hist=hist,
                         threads=threads, errors=0, index_errors=0, migrations=0))

    launch(-1, range(n))
    activities = []
    parts = list(range(groups))
    if mode == "pooled":
        parts = list(range(100, 106))
    elif mode == "reverse":
        parts.reverse()
    for step, part in enumerate(parts):
        selected = [part]
        if mode == "pooled":
            selected = [p for p, code in codes.items() if code & (1 << step)]
        ids = [sm for p in selected for sm in pairs[p]]
        context = 0 if mode == "plain" else 4201 + 19 * step
        launch(part, ids, context, 100 + step)
        if context:
            mask = sum(1 << logical[p] for p in selected)
            activities.append(dict(activity=context, logical_mask=[mask & 0xffffffff, mask >> 32],
                                   sms=len(ids), tpcs=len(selected)))
    launch(-2, range(n))
    if activities:
        # Deliberately deliver the trace in a different order from its launches.
        rows.extend(reversed(activities))
        rows.append(dict(records=len(activities), dropped=0, errors=0))
    return dict(driver="synthetic-only", observations=rows)


def synthetic_runs():
    return {mode: synthetic_run(mode) for mode in ("trace", "reverse", "plain", "pooled")}


class SyntheticGreen68(unittest.TestCase):
    def test_four_modes_permuted_and_high_mask_bits(self):
        runs = synthetic_runs()
        observations = runs["trace"]["observations"]
        masks = [row["logical_mask"] for row in observations if "activity" in row]
        self.assertIn([1 << 31, 0], masks)
        self.assertIn([0, 1], masks)
        self.assertIn([0, 2], masks)
        result = summarize(runs)
        self.assertEqual((result["sm_count"], result["distinct_tpcs"]), (68, 34))
        self.assertEqual((result["launches"], result["activities"]), (116, 74))
        self.assertEqual(result["selected_samples"], 3 * 34 * 8192 + 6 * 65536)
        self.assertEqual(result["samples"], result["selected_samples"] + 8 * 65536)
        self.assertEqual(result["sm_div_two_disagreements"], 34)
        self.assertEqual(len(result["rows"]), 34)
        for p, row in enumerate(result["rows"]):
            low = 2 * ((13 * p + 7) % 34)
            self.assertEqual(row, dict(partition=p, sm_ids=[low, low + 1],
                                       logical_tpc=(7 * p + 2) % 34,
                                       membership=1 + (17 * p + 5) % 63))
        self.assertIsNone(result["physical_gpc_tpc"])
        self.assertFalse(result["confirmed_recovery"])

    def test_property_alone_cannot_upgrade_a_66_sm_run(self):
        for mode in synthetic_runs():
            with self.subTest(mode=mode):
                rows = synthetic_run(mode, groups=33)["observations"]
                rows[0]["sm"] = 68
                with self.assertRaises(ValueError):
                    analyze_run(mode, rows)

    def test_consistent_68_sm_headers_but_only_66_control_sms(self):
        for mode, run in synthetic_runs().items():
            with self.subTest(mode=mode):
                rows = run["observations"]
                controls = [r for r in rows if r.get("partition") in (-1, -2)]
                for job in controls:
                    hist = job["hist"]
                    hist[0][1] += hist.pop()[1] + hist.pop()[1]
                with self.assertRaisesRegex(ValueError, "control"):
                    analyze_run(mode, rows)

    def test_missing_pair_in_only_one_mode(self):
        for mode in ("trace", "reverse", "plain", "pooled"):
            with self.subTest(mode=mode):
                runs = synthetic_runs()
                rows = runs[mode]["observations"]
                if mode == "pooled":
                    # Replace one pair everywhere with fresh IDs already in the controls
                    # of another partition. Collapse duplicates without losing samples.
                    for job in rows:
                        if job.get("partition", -1) < 100:
                            continue
                        counts = {}
                        for sm, value in job["hist"]:
                            counts[sm % 66] = counts.get(sm % 66, 0) + value
                        job["hist"] = [list(entry) for entry in counts.items()]
                else:
                    jobs = [r for r in rows if r.get("partition", -1) >= 0]
                    jobs[-1]["hist"] = jobs[0]["hist"]
                with self.assertRaises(ValueError):
                    summarize(runs)

    def test_one_short_run_is_internally_valid_but_disagrees_on_control_set(self):
        runs = synthetic_runs()
        runs["plain"] = synthetic_run("plain", groups=33)
        analyze_run("plain", runs["plain"]["observations"])
        with self.assertRaisesRegex(ValueError, "control sets differ"):
            summarize(runs)

    def test_swapping_two_sm_assignments_passes_in_isolation_only(self):
        runs = synthetic_runs()
        rows = runs["plain"]["observations"]
        a, b = [r for r in rows if r.get("partition") in (32, 33)]
        a["hist"], b["hist"] = b["hist"], a["hist"]
        analyze_run("plain", rows)
        with self.assertRaisesRegex(ValueError, "partition SM sets disagree"):
            summarize(runs)

    def test_swapping_two_logical_bits_passes_in_isolation_only(self):
        runs = synthetic_runs()
        rows = runs["reverse"]["observations"]
        a, b = [r for r in rows if r.get("logical_mask") in ([0, 1], [0, 2])]
        a["logical_mask"], b["logical_mask"] = b["logical_mask"], a["logical_mask"]
        analyze_run("reverse", rows)
        with self.assertRaisesRegex(ValueError, "TPC assignments disagree"):
            summarize(runs)


if __name__ == "__main__":
    unittest.main()
