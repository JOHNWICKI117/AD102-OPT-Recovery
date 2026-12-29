import copy
import unittest

from tools.gr_ids import analyze, assignments, check_planes, extract_ids, inspect, read, replay, transition


def fixture(s):
    lines = ["excluded text", f"GR_TOPO_409604 0x00409604 = 0x{s['gr_topo_hex']}",
             f"TPC die: {s['arch']} (PMC_BOOT_0=0x{s['boot0_hex']})",
             f"STAT_GPC=0x{s['stat_gpc']:08x}",
             "STATUS=[" + ", ".join(map(hex, s['status'])) + "]"]
    missing = s['map_unreadable']
    summary = f"readable={12-missing}/12 unreadable={missing}/12" if missing else "(all zero)"
    lines.append("GPC_RS_MAP 0x001200c0..0x001200ec (12 entries): nonzero=0/12 " + summary)
    slots = analyze(s)['enabled_slots']
    for i, g in enumerate(slots):
        a = 0x502608 + i*0x8000
        name = (f"unit{i}->" if i != g else "") + f"GPC{g}"
        w = s['units_words'][i]
        lines.append(f"{name} UNITS 0x{a:08x}=0x{w:08x} tpc={w & 31}  "
                     f"MYINDEX/GPCID 0x{a+16:08x}=0x{s['id_words'][i]:08x}")
    n = len(slots)
    lines.append(f"GR_UNIT_TPC sum={sum(s['printed_tpc_counts'])} (readable {n}/{n} GPCs)")
    for g, a, b in s['reported_warnings']:
        lines.append(f"TOPO WARN: GR unit GPC{g} TPC_COUNT={a} != STATUS_OPT_TPC_GPC active={b}")
    return "\r\n".join(lines)


class GrIdsTest(unittest.TestCase):
    def setUp(self):
        self.samples = read('references/community/gr-ids.json')
        self.pre, self.post = self.samples[9:11]

    def test_roundtrip(self):
        for s in self.samples:
            for enc in ('utf-16', 'utf-8-sig'):
                data = extract_ids(fixture(s).encode(enc))
                self.assertEqual(data, {k:v for k,v in s.items() if k not in ('source','attachment')})

    def test_dense_counts(self):
        result = replay(self.samples)
        self.assertEqual((result['rows'], result['outside'], result['wrong_count']), (96, 33, 22))
        self.assertEqual(inspect(self.samples[7])['lanes'][0]['outside'], list(range(6)))
        for sample in self.samples:
            lo, hi = inspect(sample)['lanes']
            self.assertEqual(lo, hi)

    def test_hypothetical_slot_encoded_word_would_be_detected(self):
        altered = copy.deepcopy(self.pre)
        altered['id_words'] = [x*257 for x in analyze(self.pre)['enabled_slots']]
        decoded = inspect(extract_ids(fixture(altered).encode()))
        self.assertFalse(decoded['dense'])
        for lane in decoded['lanes']:
            self.assertEqual(lane, dict(outside=[], wrong_count=[], distinct=True))

    def test_bad_input(self):
        text = fixture(self.pre)
        tag = "MYINDEX/GPCID 0x00502618=0x00000000"
        for changed in ['', tag+' '+tag, tag.replace('502618','50a618'),
                        tag.replace('00000000','badf5040'), tag.replace('00000000','ffffffff')]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                extract_ids(text.replace(tag,changed).encode())

    def test_map_readability(self):
        text = fixture(self.samples[3])
        self.assertEqual(extract_ids(text.encode())['map_unreadable'], 5)
        for changed in ['readable=7/12 unreadable=0/12', 'missing']:
            with self.assertRaises(ValueError):
                extract_ids(text.replace('readable=7/12 unreadable=5/12',changed).encode())

    def test_paired_limits(self):
        r = transition(self.pre, self.post)
        self.assertEqual((r['row'],r['slot']), (2,6))
        self.assertEqual((r['before'],r['after'],r['pairs']), (36,48,1728))
        self.assertEqual((r['stable'],r['stable_targets']), (12,[6]))
        self.assertEqual(sum(r['distances'].values()), 1728)
        self.assertEqual(sum(r['neither'].values()), 24*36)
        self.assertEqual(min(r['neither']), 3)
        self.assertEqual(r['neither'][3], 72)

    def test_counterexample(self):
        pre = (6,5,4,7,9,10)
        post = (4,5,7,6,9,10)
        self.assertIn(pre, assignments(analyze(self.pre)))
        self.assertIn(post, assignments(analyze(self.post)))
        self.assertEqual([i for i in range(6) if pre[i] != post[i]], [0,2,3])
        self.assertNotIn(6, (pre[2],post[2]))

    def test_equal_signatures_different_slots(self):
        outcomes = replay(self.samples)['transitions']
        self.assertEqual([r['slot'] for r in outcomes.values()], [8,6])
        self.assertEqual([r['row'] for r in outcomes.values()], [2,2])
        self.assertEqual(outcomes['A']['neither'], outcomes['C']['neither'])
        self.samples[8]['units_words'][0] ^= 1 << 16  # would evade a low-five-bit comparison
        with self.assertRaisesRegex(ValueError, 'signature collision'):
            replay(self.samples)

    def test_guard_scope(self):
        for other in (self.pre, self.samples[-1], self.samples[0]):
            with self.assertRaises(ValueError):
                transition(self.pre, other)
        with self.assertRaises(ValueError):
            assignments(analyze(self.samples[0]))

    def test_inconsistent_evidence(self):
        for index, key in [(0,'units_words'), (7,'id_words'), (9,'status'), (12,'stat_gpc')]:
            samples = copy.deepcopy(self.samples)
            samples[index][key] = 0 if key == 'stat_gpc' else []
            with self.assertRaises(ValueError):
                replay(samples)

    def test_concurrent_opt_change_is_not_the_same_result(self):
        before, after = [f['raw'] for f in read('references/community/extra-pair.json')['files']]
        check_planes(before, after, 8)
        after['OPT'][6] = 0
        with self.assertRaisesRegex(ValueError, 'unexpected change in OPT'):
            check_planes(before, after, 8)
