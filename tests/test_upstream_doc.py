"""Check the local copy-only patch and archived AD102 counts. Never run upstream code."""
import difflib
import hashlib
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "patches/ssdiag-def-counts.patch"
ARCHIVE = ROOT / "references/downloads/source-tree"
FILES = ("tools/diag-unlock.py", "tools/ssdiag/main.rs")
OLD = "in GPC-disabled rows"
NEW = OLD + " (DEF counted separately)"


def disabled_rows(mask, defective, cp):
    """Return physical slots, protected slots there, and remainder for readable AD102 data."""
    if mask not in range(4096) or len(defective) != 12 or len(cp) != 12:
        raise ValueError("invalid AD102 geometry")
    if any(v not in range(64) for v in (*defective, *cp)):
        raise ValueError("requires readable six-bit inputs")
    slots = 6 * mask.bit_count()
    marked = sum((d | c).bit_count() for g, (d, c) in enumerate(zip(defective, cp))
                 if mask & (1 << g))
    return slots, marked, slots - marked


class TestUpstreamDoc(unittest.TestCase):
    def test_archived_counts(self):
        for fixture, expected in (("local-history", (36, 2, 34)), ("screenshot", (36, 0, 36))):
            with self.subTest(fixture=fixture):
                data = json.loads((ROOT / "experiments" / (fixture + ".json")).read_bytes())
                block, = data["blocks"]
                raw = block["raw"]
                actual = disabled_rows(raw["STAT_GPC"], raw["DEFECTIVE"], raw["DISABLE_CP"])
                self.assertEqual(actual, expected)
                self.assertEqual(block["active_tpc"], 33)
                self.assertEqual(sum(r["cells"].count("GROUP") for r in block["rows"]), actual[2])

    def test_overlap_and_active_rows(self):
        # GPC0 has one overlapping marker and one CP-only marker.
        # A marker in a different, active GPC cannot reduce the disabled-row count.
        defect = [1, 4] + [0] * 10
        cp = [3, 0] + [0] * 10
        self.assertEqual(disabled_rows(1, defect, cp), (6, 2, 4))
        self.assertEqual(disabled_rows(0, defect, cp), (0, 0, 0))
        with self.assertRaises(ValueError):
            disabled_rows(1, [0xBADF5040] + [0] * 11, cp)

    def test_wording_only(self):
        chunks = PATCH.read_text(encoding="utf-8").split("diff --git ")
        self.assertEqual(len(chunks), 3)
        self.assertEqual(chunks[0], "")
        for path, chunk in zip(FILES, chunks[1:]):
            lines = chunk.splitlines()
            self.assertEqual(lines[:3], [f"a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}"])
            removed = [s[1:] for s in lines[3:] if s.startswith("-")]
            added = [s[1:] for s in lines[3:] if s.startswith("+")]
            self.assertEqual(len(removed), 3)
            self.assertTrue(all(s.count(OLD) == 1 and NEW not in s for s in removed))
            self.assertEqual(added, [s.replace(OLD, NEW) for s in removed])

    @unittest.skipUnless(ARCHIVE.is_dir(), "requires local, untracked upstream text archive")
    def test_patch_matches_pinned_sources(self):
        manifest = json.loads((ROOT / "references/source-manifest.json").read_bytes())
        self.assertEqual(manifest["commit"], "3a2144d24ebd7118f0087cd62a22d58d1f9511b3")
        expected = []
        for path in FILES:
            raw = (ARCHIVE / path).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), manifest["files"][path]["sha256"])
            original = raw.decode("utf-8")
            self.assertEqual(original.count(OLD), 3)
            modified = original.replace(OLD, NEW)
            expected.append(f"diff --git a/{path} b/{path}")
            expected.extend(difflib.unified_diff(original.splitlines(), modified.splitlines(),
                                                 "a/" + path, "b/" + path, n=2, lineterm=""))
        self.assertEqual(PATCH.read_bytes(), ("\n".join(expected) + "\n").encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
