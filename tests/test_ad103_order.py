"""Offline representative-only replay and 33-to-34 permutation tests."""
from collections import Counter
from itertools import permutations
from struct import pack_into
import unittest

from tools import ad103_order as a
from tools import pair_shift as p


def synthetic():
    lines = ['test AD103_SM_ORDER: gr=0 numSm=66 numTpc=33']
    for sm, g, k, q, v in a.expand(a.pinned(), 'first_rotate_longest_virtual'):
        lines.append(f'test AD103_SM_ORDER: sm={sm} gpc={g} localTpc={k} globalTpc={q} '
                     f'vgpc=0 migratable=0 ugpu=0 cpc=0 vtpc={v}')
    return lines


class ArchiveTests(unittest.TestCase):
    def test_projected_digest(self):
        lines = synthetic()
        rows = a.sections('\n'.join(lines * 2))
        self.assertEqual(a.projection(rows), a.PROJECTION)
        self.assertEqual(len({sm for sm, *_ in rows}), 33)
        self.assertEqual(a.replay(), dict(rotate=0, longest=0, first=0, virtual=0, last=33))

    def test_repeated_headers_are_not_pair_coverage(self):
        lines = synthetic()
        for bad in (lines, lines*3, lines+lines[1:], lines+lines[:-1],
                    lines+[lines[0], lines[1].replace('vtpc=0', 'vtpc=1')]+lines[2:]):
            with self.assertRaises(ValueError):
                a.sections('\n'.join(bad))

    def test_index_and_provenance(self):
        lines = synthetic()
        for old, new in [('sm=0', 'sm=1'), ('globalTpc=0', 'globalTpc=1'), ('cpc=0', 'cpc=1')]:
            with self.assertRaises(ValueError):
                a.sections('\n'.join(lines*2).replace(old, new))
        wrong = '\n'.join(lines*2).replace('gpc=3 localTpc=0', 'gpc=4 localTpc=0')
        self.assertNotEqual(a.projection(a.sections(wrong)), a.PROJECTION)

    def test_window_offsets_and_short_group(self):
        f = a.pinned()
        raw = bytearray(16384)
        pack_into('<I', raw, 0xc1c, 0xf88)
        pack_into('<4I', raw, 0xc38, 1, 1, 1, 63)
        pack_into('<4I', raw, 0x760, 1, 1, 0, 15)
        pack_into('<I', raw, 0x790, 1)
        archive = a.archived_layers(raw)
        self.assertEqual(archive, a.facts(f))
        groups = a.active(archive, f['assumed_widths'])
        self.assertEqual(list(groups), [0, 1, 2, 4, 5, 6])
        self.assertEqual(groups[2], (62, 0, 1))
        with self.assertRaisesRegex(ValueError, 'layer mismatch'):
            a.active(archive, [6]*7)
        with self.assertRaisesRegex(ValueError, 'length'):
            a.archived_layers(raw[:-4])

    def test_changing_a_layer_invalidates_classification(self):
        f = a.pinned()
        for field in ('CTRL', 'OVR', 'RECONF', 'DEFECTIVE', 'DISABLE_CP'):
            row = a.facts(f)
            row[field][2] ^= 1
            with self.assertRaises(ValueError):
                a.active(row, f['assumed_widths'])


class ShiftTests(unittest.TestCase):
    def test_two_paired_records(self):
        results = p.replay()
        self.assertEqual((results['A'].pop('slot'), results['C'].pop('slot')), (8, 6))
        self.assertEqual(results['A'], results['C'])
        self.assertEqual(sum(results['A']['unchanged'].values()), 36*48)

    def test_change_identity_is_irrelevant_to_q_distribution(self):
        before = {s: 62 if s < 3 else 63 for s in (0, 1, 2, 4, 5, 6)}
        for slot in (0, 1, 2):
            out = p.compare(before, {**before, slot: 63})
            self.assertEqual(out['new'], {i: 432 for i in range(4)})
            self.assertEqual(out['fixed'], 12)

    def test_require_exact_change(self):
        _, x, y = next(p.stages())
        for z in (x, {**y, 8: 61}, {**y, 6: 63}, {**y, 6: 61}, {**y, 12: 63}):
            with self.assertRaises(ValueError):
                p.compare(x, z)

    def test_independent_formula(self):
        # Write down q directly for each physical position in this bit-zero
        # profile. Group start is its rank in the cyclic list of six GPCs.
        for name, before, after in p.stages():
            for active, start in ((before, 3), (after, 2)):
                solutions = p.assignments(active)
                for slots, table in solutions.items():
                    for (s, bit), q in table.items():
                        offset = (slots.index(s) - start) % 6
                        rank = [0, 2, 4, 1, 3, 5].index(bit) - (active[s] == 62)
                        self.assertEqual(q, 6*rank + offset)

    def test_independent_combinatorics(self):
        # For the changed slot a pre-index of 0..2 and post-index of 2..5
        # imply start offsets of 3..5 and 0..3. Other assignments are arbitrary.
        offsets = Counter(6 + new - old for old in (3, 4, 5) for new in range(4))
        ways = len(list(permutations(range(2)))) * len(list(permutations(range(3))))
        expected = {i: count*ways**2 for i, count in offsets.items()}
        self.assertEqual(p.replay()['C']['shifts'], expected)
