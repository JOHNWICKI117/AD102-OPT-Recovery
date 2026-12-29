from itertools import permutations
from struct import pack_into
import unittest

from tools.grfs_extract import extract, projection, queries, sm_pairs
from tools.tpc_rank import enabled, predict
from tools.tpc_rank_check import (BOOTS, TEXT, PREDICTIONS, external, boot, observation,
                                  pair_table, read, replay, search)


def render_response(buf):
    return f'CTRL cmd=0x0 status=0x00000000 size={len(buf)} in=00 out={buf.hex()}'


class RankTest(unittest.TestCase):
    def test_two_predictions_and_three_exploratory_reports(self):
        scores, local = replay()
        self.assertEqual([s['pairs'] for s in scores.values()], [23,19,11,41,64])
        self.assertEqual([s['mismatches'] for s in scores.values()], [0]*5)
        self.assertEqual([s['increasing_bit_errors'] for s in scores.values()], [16,10,6,28,44])
        self.assertEqual([s['compact_first_errors'] for s in scores.values()], [20,15,9,35,55])
        self.assertEqual([s['count_only_gpc_maps'] for s in scores.values()], [6,24,2,720,725760])
        self.assertEqual(local['scores']['count_only_gpc_maps'], 36)
        self.assertEqual(local['scores']['mismatches'], 0)
        self.assertEqual(local['possible_short_slots'], {'local-history':[5,6,7],'screenshot':[6,7,8]})

    def test_local_inverse(self):
        self.assertEqual(search(observation()), dict(tested=216,exact=[[0,0,0]],
                                                    groups_alone=[[0,0,0]],next_best_errors=5))

    def test_groups_alone_can_hide_a_pair_swap(self):
        pairs = observation()
        self.assertEqual(pairs[0][0],pairs[6][0])
        pairs[0],pairs[6] = pairs[6],pairs[0]
        result = search(pairs)
        self.assertFalse(result['exact'])
        self.assertEqual(result['groups_alone'], [[0,0,0]])

    def test_independent_enumeration(self):
        # The full-group subsequence independently fixes a unique shared plane order.
        for r in read(TEXT) + read(BOOTS):
            masks = [v for p,v in r['physical_tpc']]
            width = max(masks).bit_length()
            compatible = []
            for planes in permutations(range(width)):
                rows = [[g,(v & ((1<<p)-1)).bit_count()] for p in planes
                        for g,v in enumerate(masks) if v & (1<<p)]
                if rows == r['pair_coordinates']:
                    compatible.append(planes)
            self.assertEqual(compatible, [tuple(range(0,width,2))+tuple(range(1,width,2))])

    def test_all_cases_also_fit_a_counts_only_rule(self):
        for r in read(TEXT) + read(BOOTS):
            width = max(r['logical_counts'])
            assumed = [((1<<n)-1) << (width-n) for n in r['logical_counts']]
            self.assertEqual(predict(assumed), r['pair_coordinates'])
        # Equal counts, different positions in a constructed input, different predictions.
        self.assertNotEqual(predict([0x3e,0x3f]), predict([0x3d,0x3f]))

    def test_map_and_masks_must_agree(self):
        s = read(TEXT)[0]
        self.assertEqual(s['chiplets'], [0,2,3,4])
        self.assertIsNone(s['optional_mask'])
        for name,value in [('chiplets',[0,1,2,3]), ('optional_mask',0),
                           ('logical_counts',[6,5,6,6]), ('tpc_masks',[63,62,63,63])]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                external(dict(s,**{name:value}))

    def test_no_hindsight_rotation(self):
        s = read(BOOTS)[1]
        fixed = read(PREDICTIONS)['cases'][1]
        s['pair_coordinates'] = s['pair_coordinates'][1:] + s['pair_coordinates'][:1]
        self.assertEqual(external(s,fixed)['mismatches'], 64)

    def test_duplicates(self):
        s = read(TEXT)[1]
        s['pair_coordinates'][1] = s['pair_coordinates'][0]
        with self.assertRaises(ValueError):
            external(s)

    def test_synthetic_batch_success_with_failed_entries(self):
        batch = [(1,0,1,0)] + [(k,31 if i else 0,i,0 if i else v)
                                for k,v in ((2,0),(3,14),(4,0)) for i in range(16)]
        self.assertEqual(projection(batch,1), [[0],[14]])
        batch[1] = (2,31,0,0)
        with self.assertRaisesRegex(ValueError, 'failed active'):
            projection(batch,1)

    def test_query_binary_vs_printed(self):
        buf = bytearray(1928)
        pack_into('<H',buf,0,1)
        pack_into('<H2xIII',buf,8,2,0,1,4)
        lines = [render_response(buf),'batch st=0','  q0  type=2 status=0    d0=0x1 d1=0x4']
        self.assertEqual(queries(lines,1,1), [(2,0,1,4)])
        lines[-1] = lines[-1].replace('d1=0x4','d1=0x3')
        with self.assertRaisesRegex(ValueError,'query fields'):
            queries(lines,1,1)

    def test_two_table_formats(self):
        short, long = bytearray(26912), bytearray(9240)
        lines = ['','GR_GET_GLOBAL_SM_ORDER st=0 numSm=2 numTpc=1']
        for i in range(2):
            pack_into('<7H',short,14*i,0,0,i,0,0,0,0)
            pack_into('<9H',long,18*i,0,0,i,0,0,0,0,0,0)
            lines.append(f' sm{i} 0 0 {i} 0 0 0 0 0 0')
        pack_into('<HH',short,3360,2,1)
        pack_into('<HH',long,9216,2,1)
        lines[0] = render_response(long)
        self.assertEqual(pair_table(short), sm_pairs(lines,1,[1]))
        short[14] = 1
        with self.assertRaisesRegex(ValueError, 'split SM'):
            pair_table(short)
        lines[-1] = lines[-1].replace('sm1 0','sm1 1')
        with self.assertRaisesRegex(ValueError,'SM fields'):
            sm_pairs(lines,1,[1])

    def test_fixed_inputs(self):
        for fn,die in [(extract,'AD104'),(boot,'AD102')]:
            with self.assertRaises(ValueError):
                fn(b'wrong source',die)
        for bad in [False, 0, -1, 65536]:
            with self.assertRaises(ValueError):
                enabled(bad)
