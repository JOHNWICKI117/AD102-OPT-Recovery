import copy
from itertools import product
from struct import pack_into
import unittest

from tools.pes_order import (GA106, EVIDENCE, check_pairs, common_planes, compatible_slots,
                             distinguish, frozen, grouped, read, replay, weave)
from tools.pes_trace import fields_580, read_ga106
from tools.tpc_rank import predict


class PesOrderTest(unittest.TestCase):
    def setUp(self):
        self.f = read(GA106)
        self.row = read(EVIDENCE)[-1]
        self.pairs = self.row['pair_coordinates']

    def test_assignments(self):
        maps = compatible_slots([31,27,31], [4,5,5])
        self.assertEqual(maps, [[1,0,2],[1,2,0]])
        self.assertEqual({tuple(self.f['by_slot'][p] for p in order) for order in maps}, {(27,31,31)})
        self.f['logical_to_slot'].pop()
        with self.assertRaisesRegex(ValueError,'missing assignment'):
            frozen(self.f,self.row)

    def test_wrong_pairs(self):
        result = frozen(self.f,self.row)
        self.assertEqual(result['measured'], [0,1,2,5,8,11])
        self.assertEqual(result['counts_only'], [2,5,8,11])
        self.assertEqual(result['disagree'], [0,1,2,8])
        self.assertEqual(result['observed_local'], [[0,2,3,1],[0,2,4,1,3],[0,2,4,1,3]])
        self.assertEqual([g for g,k in self.pairs], [(i+1)%3 for i in range(14)])

    def test_altered_forecast_rejected(self):
        self.f['measured']['order'] = self.pairs
        with self.assertRaisesRegex(ValueError,'frozen prediction'):
            frozen(self.f,self.row)

    def test_shared_plane_order(self):
        masks = [27,31,31]
        self.assertFalse(common_planes(masks,self.pairs,5))
        self.assertEqual(common_planes(masks,predict(masks),5), [(0,2,4,1,3)])
        # If the missing position were 3 instead of 2, the local sequences alone would fit.
        self.assertEqual(common_planes([23,31,31],self.pairs,5), [(0,2,4,1,3)])
        self.assertNotEqual(predict([23,31,31]), self.pairs)

    def test_complete_coordinates(self):
        pairs = copy.deepcopy(self.pairs)
        pairs[0] = pairs[1]
        with self.assertRaisesRegex(ValueError, 'coordinates'):
            check_pairs([27,31,31],pairs)
        with self.assertRaisesRegex(ValueError, 'coordinates'):
            check_pairs([27,31,31],self.pairs[:-1])

    def test_fitted_limits(self):
        _, fits, possible = replay()
        self.assertEqual(len(fits['external']), 6)
        for mode in ('rotate','longest'):
            checks = [s[mode] for s in fits['external'].values()]
            self.assertEqual([s['pair_errors'] for s in checks], [0]*6)
            self.assertEqual([s['virtual_errors'] for s in checks], [0,0,0,None,None,0])
            self.assertEqual(possible[mode]['ga106'], [[2],[3]])
            self.assertEqual(possible[mode]['local'], list(map(list,product((0,1),repeat=3))))

    def test_equivalence_by_bucket_population(self):
        for mode in ('rotate','longest'):
            seen = {}
            for mask in range(1,64):
                sizes = tuple(((mask >> (2*i)) & 3).bit_count() for i in range(3))
                projection = grouped([mask],[0,0,1,1,2,2],mode)
                self.assertEqual(projection, seen.setdefault(sizes,projection))
            self.assertEqual(len(seen),26)

    def test_published_ad102_cases(self):
        a,b,c = distinguish()
        self.assertEqual([a['masks'],b['masks'],c['masks']], [[55,59],[62,59],[62,62]])
        self.assertEqual(a['predicted']['rotate'], [[0,2,3,1,4]]*2)
        self.assertEqual(a['predicted']['longest'], [[0,3,2,1,4]]*2)
        self.assertEqual(b['predicted']['rotate'], [[0,2,3,1,4],[1,3,0,2,4]])
        self.assertEqual(b['predicted']['longest'], [[0,3,2,1,4],[1,3,0,2,4]])
        self.assertFalse(c['distinguishes'])
        self.assertEqual(c['predicted']['rotate'], [[1,3,0,2,4]]*2)

    def test_conditional_signature_survives_group_reordering(self):
        a = distinguish()[0]
        for mode in ('rotate','longest'):
            for masks in [[55,59]+[63]*9,[63]*5+[59]+[63]*4+[55]]:
                order, _ = grouped(masks,[0,0,1,1,2,2],mode)
                seq = [[k for g,k in order if g == i] for i,m in enumerate(masks) if m != 63]
                self.assertEqual(sorted(seq), a['predicted'][mode])

    def test_weave_priorities_and_empty_queue(self):
        self.assertEqual(weave([[1],[],[2,3],[4]],'rotate'),[2,4,1,3])
        self.assertEqual(weave([[1],[],[2,3],[4]],'longest'),[2,1,4,3])
        self.assertEqual(weave([[1],[],[2,3],[4]],'natural'),[1,2,4,3])
        with self.assertRaises(ValueError):
            weave([[]],'rotate')

    def test_internal_580_offsets(self):
        buf = bytearray(34592)
        pack_into('<HH',buf,4320,28,14)
        for i in range(28):
            g,k = self.pairs[i//2]
            pack_into('<9H',buf,18*i,g,k,i%2,i//2,0,0,0,0,self.row['virtual'][i//2])
        self.assertEqual(fields_580(buf),(self.pairs,self.row['virtual']))
        buf[18+16] = 1
        with self.assertRaisesRegex(ValueError,'split pair'):
            fields_580(buf)
        with self.assertRaises(ValueError):
            fields_580(bytearray(26912))
        with self.assertRaises(ValueError):
            read_ga106(b'unpinned file')
