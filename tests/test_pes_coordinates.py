"""Checks for logical-versus-physical support and archived PPC responses."""
import struct
import unittest

from tools import pes_coordinates as p


class Coordinates(unittest.TestCase):
    def test_different_support_at_same_index(self):
        rows = p.read(p.OUT)
        result = p.replay(rows)
        self.assertEqual(sum(map(len, result['crossed'].values())), 6)
        self.assertEqual(sum(len(r['active']) for r in rows if 'active' in r), 25)
        self.assertEqual(sum(len(r['ppc']) for r in rows if 'active' not in r), 40)
        self.assertEqual(sum(sum(n > 0 for n in r['num']) for r in rows), 33)
        for r, gap, last in [(rows[0], 1, 4), (rows[1], 0, 5), (rows[4], 0, 11)]:
            self.assertGreater(r['num'][gap], 0)
            self.assertEqual(r['ppc'][gap], 0)
            self.assertEqual(r['num'][last], 0)
            self.assertGreater(r['ppc'][last], 0)

    def test_direct_mask_cannot_be_substituted_for_logical(self):
        rows = p.read(p.OUT)
        rows[0]['logical_ppc'][1] = rows[0]['ppc'][1]
        with self.assertRaises(ValueError):
            p.replay(rows)

    def test_do_not_compact_ppc(self):
        rows = p.read(p.OUT)
        rows[4]['ppc'].reverse()
        with self.assertRaises(ValueError):
            p.replay(rows)

    def test_paired_arrays_are_version_specific(self):
        for entries in (12, 16):
            w = entries*32
            header = struct.pack('<I4xI20x', 0x20800a30, w)
            one = header + struct.pack('<I', 7) + bytes(w-4)
            positions = 32, len(one)+32
            self.assertEqual(p.ppc_table(one*2, positions, entries), [7] + [0]*(entries-1))
            for corrupt in (one[:-1], bytes(len(one)), one[:-1]+bytes([1])):
                with self.assertRaises(ValueError):
                    p.ppc_table(one+corrupt, positions, entries)
            with self.assertRaises(ValueError):
                p.ppc_table(one*2, positions, 28-entries)

    def test_failed_outputs_excluded(self):
        def ctrl(cmd, status, raw):
            return (f'CTRL cmd=0x{cmd} status=0x{status:08x} size={len(raw)} '
                    f'in={bytes(len(raw)).hex()} out={raw.hex()}')

        def probe(a, b):
            return [ctrl('20801233', a, struct.pack('<16xII', 4, 7)),
                    ctrl('20800168', b, struct.pack('<14I', 4, 0, 7, 6, *p.GROUPS)),
                    f'index  4: GR_GET_PPC_MASK st={a:#x} 0x7 | PES_INFO st={b:#x} numPes=0']

        self.assertEqual(p.trace_row(probe(0, 0), 2, 4), (0, 7, 7))
        self.assertIsNone(p.trace_row(probe(31, 31), 2, 4))
        with self.assertRaises(ValueError):
            p.trace_row(probe(0, 31), 2, 4)

    def test_absent_cpc_is_not_zero(self):
        self.assertEqual(p.auxiliary(bytes(14), 1, 7), [0, 0, 0])
        self.assertEqual(p.auxiliary(bytes(14)+b'\1\0\0\0', 1, 9), [0, 0, 0, 1])
        with self.assertRaises(ValueError):
            p.auxiliary(bytes(14), 1, 9)
