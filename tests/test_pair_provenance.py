"""Cross-check public extracts offline. Only the local CSVs can be rehashed here."""
from copy import deepcopy
import json
import unittest

from tools import check_community as a
from tools import check_sample_c as c


def load(name):
    return json.loads((a.SUBSETS / name).read_bytes())


class PairProvenance(unittest.TestCase):
    def setUp(self):
        self.extra = load("extra-pair.json")
        self.identity = load("c-identity.json")
        self.paired = load("c-paired.json")
        self.archive = json.loads(a.REPORT.read_bytes())

    def test_a_distinct_comments_and_precheck_source(self):
        # report() checks both pinned CSV byte hashes and rebuilds the five-field report.
        self.assertEqual(self.archive, a.report())
        early, late = self.extra["files"]
        pre = self.extra["experiment_precheck"]
        before, after = (self.archive["sources"][k] for k in ("before", "after"))
        self.assertEqual(self.extra["sample"], "A")
        for key in ("capture_times_known", "same_boot_proven", "simultaneous_precheck"):
            self.assertIs(self.extra[key], False)
        self.assertEqual([early["phase"], late["phase"]],
                         ["earlier_separate_diagnostic", "later_report_post_diagnostic"])
        self.assertEqual(early["comment"], self.extra["source"] + "#issuecomment-8154116116")
        self.assertEqual(late["comment"], self.extra["source"] + "#issuecomment-8155594357")
        self.assertEqual(pre["comment"], late["comment"])
        self.assertEqual(pre["comment_date_utc"], late["comment_date_utc"])
        self.assertLess(early["comment_edited_utc"], pre["comment_date_utc"])
        self.assertEqual(early["sha256"], "cc7a63cb7559812cf9bcd368da356a95c75f7972ade72d0713980ee2843eddfe")
        self.assertTrue(early["url"].endswith("/36933297/ssdiag_AD102.txt"))
        self.assertEqual(late["sha256"], after["sha256"])
        self.assertTrue(late["url"].endswith("/36934911/" + after["file"]))
        self.assertEqual(len({early["sha256"], before["sha256"], late["sha256"]}), 3)
        self.assertEqual(pre["git_blob_sha1"], before["git_blob_sha1"])
        self.assertEqual(pre["source"], before["source_url"] + "#L5-L16")
        lo, hi = pre["lines_1based"]
        self.assertEqual(list(range(lo, hi + 1)), before["source_lines"])
        lo, hi = late["lines_1based"]["die_and_arrays_range"]
        self.assertTrue(all(lo <= n <= hi for n in after["source_lines"]))

    def check_a_pre(self, pre):
        self.assertEqual(pre["role"], "A_experiment_precheck_5_fields")
        unknown = {"DEFECTIVE", "DISABLE_CP", *c.MASKS}
        self.assertEqual(set(pre["raw"]), set(a.FIELDS) | unknown)
        for key in unknown:
            self.assertIsNone(pre["raw"][key], key)
        before = a.load_rows("before")
        for field in a.FIELDS:
            self.assertEqual(pre["raw"][field], [r[field] for r in before])
        compared = len(before) * len(a.FIELDS)
        self.assertEqual(compared, self.archive["words_compared"])
        self.assertEqual(pre["shared_values_compared"], compared)
        self.assertEqual(pre["shared_values_matching"], compared)

    def test_a_missing_fields_are_not_imputed_from_earlier_diagnostic(self):
        self.check_a_pre(self.extra["experiment_precheck"])
        for field in ("DEFECTIVE", "DISABLE_CP", *c.MASKS):
            with self.subTest(field=field), self.assertRaises(AssertionError):
                pre = deepcopy(self.extra["experiment_precheck"])
                pre["raw"][field] = self.extra["files"][0]["raw"][field]
                self.check_a_pre(pre)

    def test_a_full_diagnostics_and_csvs(self):
        early, late = self.extra["files"]
        for stage, full in (("before", early), ("after", late)):
            raw = full["raw"]
            rows = a.load_rows(stage)
            for field in a.FIELDS:
                self.assertEqual(raw[field], [row[field] for row in rows])
            for field in ("DEFECTIVE", "DISABLE_CP"):
                self.assertEqual(raw[field], [0] * 12)
            self.assertEqual([raw[field] for field in c.MASKS], [63, 63, 0])
            enabled = [g for g in range(12) if not raw["STAT_GPC"] & (1 << g)]
            active = [6 - word.bit_count() for word in raw["STATUS"]]
            self.assertEqual(full["printed_gpcs"], enabled)
            self.assertEqual(full["gr_unit_tpc_by_slot"], [active[g] for g in enabled])
            self.assertEqual(full["active_tpc_by_gpc"], active)
            self.assertEqual(full["gr_unit_tpc"], sum(active))
            self.assertEqual(full["reported_tpc"], sum(active))
            self.assertEqual(full["reported_sm"], 2 * sum(active))
            self.assertIsNone(full["cuda_sm_count"])
        changes = [dict(field=k, gpc=g, before=x, after=y)
                   for k in c.VECTORS
                   for g, (x, y) in enumerate(zip(early["raw"][k], late["raw"][k], strict=True))
                   if x != y]
        self.assertCountEqual(self.extra["changed_words"], changes)
        self.assertCountEqual(self.archive["changes"], changes)
        self.assertEqual({entry["gpc"] for entry in changes}, {8})

    def test_c_attachment_phase_and_source_binding(self):
        summary = c.validate(self.paired)
        self.assertEqual(summary["source_event_count"], 1)
        self.assertIs(summary["sm_id_and_arithmetic_verified"], False)
        self.assertEqual(self.identity["report"], self.paired["source"])
        attachments = self.identity["attachments"]
        by_role = {item["role"]: item for item in attachments}
        self.assertEqual(len(attachments), 6)
        for key in ("role", "url", "sha256"):
            self.assertEqual(len({item[key] for item in attachments}), 6)
        for item in attachments:
            for start, stop in item["lines_1based_inclusive"]:
                self.assertTrue(1 <= start <= stop <= item["line_count"])
        # Three URLs are shared with the original six-file extraction.
        for role, index in (("before_runtime_text", 1), ("after_runtime_text", 3),
                            ("after_runtime_json", 5)):
            new = by_role[role]
            existing = self.paired["files"][index]
            for key in ("url", "sha256"):
                self.assertEqual(new[key], existing[key])
            for n in existing["lines_1based"]:
                self.assertTrue(any(lo <= n <= hi for lo, hi in new["lines_1based_inclusive"]))
        for role, file_id, digest in (
                ("before_runtime_json", "36971530", "ff1637f526419553ecbe52afad85d6780d4b924a5a3afc0c4520c2df425daa58"),
                ("after_device_order", "36971534", "9ec0552bf50e0d69d2724741ddfb8e7434dfbeea6a978d1cb12a600f21de3c2f"),
                ("before_counts", "36971533", "b955310fed05120da85eeaace4b594a0c88fda4def26bf31f2557183731b14af")):
            self.assertIn("/files/" + file_id + "/", by_role[role]["url"])
            self.assertEqual(by_role[role]["sha256"], digest)
        for role in ("before_runtime_json", "after_runtime_json"):
            self.assertEqual(by_role[role]["line_count"], 57)
            for n in self.identity["observations"]["runtime_json_changed_lines_1based"]:
                self.assertTrue(any(lo <= n <= hi for lo, hi in by_role[role]["lines_1based_inclusive"]))

    def check_c_devices(self, observations):
        target = observations["target"]
        other = observations["other_device"]
        self.assertEqual(target["model"], "GeForce RTX 4070 Ti SUPER")
        self.assertNotIn("model", other)
        for item, cuda, smi in ((target, 0, 1), (other, 1, 0)):
            self.assertIs(item["model_and_bus_match_before_after"], True)
            self.assertIs(item["model_and_bus_match_post_smi_cuda"], True)
            self.assertEqual(item["post_nvidia_smi_index"], smi)
            self.assertEqual(item["cuda_ordinal_before_after"], [cuda, cuda])
            self.assertEqual(item["cuda_attribute_16_rc_before_after"], [0, 0])
        counts = [self.paired["files"][i]["cuda_sm_count"] for i in (1, 3, 5)]
        self.assertEqual(counts, [66, 68, 68])
        self.assertEqual(target["cuda_attribute_16_before_after"], counts[:2])
        self.assertEqual(other["cuda_attribute_16_before_after"], [36, 36])

    def test_c_two_ordinals_one_event_no_kernel_or_stress_claim(self):
        obs = self.identity["observations"]
        self.check_c_devices(obs)
        self.assertEqual(obs["runtime_json_generation_offset_seconds"], [0, 21])
        self.assertEqual(obs["runtime_json_changed_lines_1based"], [4, 16, 30])
        for flag in ("unique_physical_board_verified", "cuda_kernel_launched_by_query",
                     "scheduled_sm_ids_observed", "cpu_reference_check_supplied",
                     "thermal_or_stability_test_supplied"):
            self.assertIs(obs[flag], False)
        for key, bad in (("post_nvidia_smi_index", 0), ("cuda_ordinal_before_after", [1, 1]),
                         ("cuda_attribute_16_before_after", [36, 36]),
                         ("model_and_bus_match_before_after", False)):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                altered = deepcopy(obs)
                altered["target"][key] = bad
                self.check_c_devices(altered)

    def test_equal_sm_totals_do_not_merge_a_and_c(self):
        self.assertEqual(self.extra["gpu"]["pci_id"], self.paired["gpu"]["pci_id"])
        for field in ("subsystem", "vbios"):
            self.assertNotEqual(self.extra["gpu"][field], self.paired["gpu"][field])
        for a_file, c_file in zip(self.extra["files"], self.paired["files"][0:4:2], strict=True):
            self.assertEqual(a_file["reported_sm"], c_file["reported_sm"])
            self.assertNotEqual(a_file["comment"], self.identity["report"])
            for field in ("STAT_GPC", "OPT", "RECONF"):
                self.assertNotEqual(a_file["raw"][field], c_file["raw"][field])


if __name__ == "__main__":
    unittest.main()
