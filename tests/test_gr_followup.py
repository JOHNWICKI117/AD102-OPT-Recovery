import copy
from itertools import permutations
import unittest

from tools.gr_followup import common_orders, extract, order_test, read, replay


def emit(s, *, table):
    lines = ["ignored text", f"GR_TOPO_409604 0x00409604 = 0x{s['gr_topo_hex']}",
             f"TPC die: {s['arch']} (PMC_BOOT_0=0x{s['boot0_hex']})",
             f"STAT_GPC=0x{s['stat_gpc']:08x}"]
    if table:
        for i, word in enumerate(s['status']):
            lines.append(f"GPC{i} 0x{word:08x}" + " 0x00000000"*4)
    else:
        lines.append("STATUS=[" + ", ".join(map(hex, s['status'])) + "]")
    enabled = [i for i in range(len(s['status'])) if not s['stat_gpc'] & (1 << i)]
    for unit, slot in enumerate(enabled):
        name = (f"unit{unit}->" if unit != slot else "") + f"GPC{slot}"
        w = s['units_words'][unit]
        lines.append(f"{name} UNITS 0x00000000=0x{w:08x} tpc={w & 31} MYINDEX/GPCID")
    n = len(enabled)
    lines.append(f"GR_UNIT_TPC sum={sum(s['printed_tpc_counts'])} (readable {n}/{n} GPCs)")
    for g, a, b in s['reported_warnings']:
        lines.append(f"TOPO WARN: GR unit GPC{g} TPC_COUNT={a} != STATUS_OPT_TPC_GPC active={b}")
    return "\r\n".join(lines)


class GrFollowup(unittest.TestCase):
    def setUp(self):
        self.samples = read('references/community/gr-followup.json')
        self.rows = replay(self.samples)

    def test_two_encodings_and_two_status_forms(self):
        for s in self.samples:
            for table, encoding in [(False,'utf8'), (True,'utf-16')]:
                observed = extract(emit(s, table=table).encode(encoding))
                self.assertEqual(observed, {k:v for k,v in s.items() if k not in ('source','attachment')})

    def test_skip_only_order_rejected(self):
        self.assertEqual(order_test(self.rows),
                         dict(A=8709120, B=8709120, C=8709120, AB=0, AC=0, BC=0, ABC=0))
        self.assertEqual([r['positional_match'] for r in self.rows], [False, False, True, True, False])
        self.assertTrue(all(r['ascending_model_match'] for r in self.rows))

    def test_direct_witness(self):
        # Pairs of persistent slots ordered oppositely in the two records.
        for i,j,x,y in [(0,1,4,2), (0,2,4,0), (1,2,2,0)]:
            for record, first, second in [(self.rows[i], x,y), (self.rows[j], y,x)]:
                counts = dict(zip(record['enabled_slots'], record['status_counts']))
                self.assertEqual((counts[first],counts[second]), (5,6))
                self.assertEqual(record['gr_counts'], [5,5]+[6]*9)

    def test_brute_force_crosscheck(self):
        # The small fixture includes an unsorted target and a disabled slot.
        a = dict(enabled_slots=[0,2,3,4], status_counts=[5,5,4,6], gr_counts=[5,6,4,5])
        b = dict(enabled_slots=[0,1,2,4], status_counts=[4,5,6,6], gr_counts=[5,6,6,4])
        for cases in [[a],[b],[a,b]]:
            total = 0
            for order in permutations(range(5)):
                good = True
                for case in cases:
                    counts = dict(zip(case['enabled_slots'],case['status_counts']))
                    good &= [counts[k] for k in order if k in counts] == case['gr_counts']
                total += int(good)
            self.assertEqual(common_orders(cases,size=5),total)

    def test_dense_and_status_indices_differ(self):
        self.assertEqual([x[0] for x in self.rows[0]['mismatch_rows']], [0,1,3,6])
        self.assertEqual([x[0] for x in self.samples[0]['reported_warnings']], [0,2,4,7])
        self.samples[0]['reported_warnings'][1][0] = 1
        with self.assertRaises(ValueError):
            replay(self.samples)

    def test_duplicate_ignored_high_bit(self):
        duplicate = copy.deepcopy(self.samples[0])
        duplicate['stat_gpc'] |= 1 << 12
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            replay([*self.samples, duplicate])

    def test_incomplete_or_mixed_dump(self):
        s = emit(self.samples[0], table=True)
        for edited in (s+s, s.replace('unit1->GPC2','unit1->GPC1'),
                       s.replace('11/11','10/11'),s.replace('0x00440005','0xbadf5040')):
            with self.assertRaises(ValueError):
                extract(edited.encode())
