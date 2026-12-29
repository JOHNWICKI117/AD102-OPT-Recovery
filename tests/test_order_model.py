"""Independent exhaustive controls for the fixed-order comparison."""
from itertools import permutations
import json
import unittest
from tools.order_model import analyze, choices, order_count, predecessors, signature, query, ROOT, OUT

class Priority(unittest.TestCase):
    def test_free(self):
        self.assertEqual(order_count([0]*12),479001600)
        self.assertEqual(len(choices(range(6), [0]*12)),60)

    def test_transitive_constraint_through_absent_group(self):
        p=predecessors([((0,1,2,3,4,5),(0,1,2)), ((2,3,4,5,6,7),(2,3,4))],8)
        self.assertTrue(p[6] & 1)
        for o in choices((0,1,4,5,6,7),p):
            self.assertNotIn(6,o[:2])

    def test_independent_enumeration(self):
        observations=[((0,1,2,4,5,6),(0,2,4)),((0,1,2,3,5,6),(0,2,3))]
        p=predecessors(observations,7)
        def restrict(seq,active):
            x,y,z,*_=[i for i in seq if i in active]
            return (*sorted([x,y]),z)
        allowed=[s for s in permutations(range(7))
                 if all(restrict(s,gs)==cut for gs,cut in observations)]
        self.assertGreater(len(allowed),1)
        self.assertEqual(order_count(p),len(allowed))
        for missing in range(7):
            active=set(range(7))-{missing}
            self.assertEqual(set(choices(active,p)),{restrict(s,active) for s in allowed})

    def test_cycle(self):
        with self.assertRaises(ValueError):
            predecessors([(range(6),(0,1,2)),(range(6),(2,1,0))])

    def test_unknown_example_and_mask_checks(self):
        records=json.loads((ROOT/"experiments/layouts.json").read_bytes())["records"]
        example=query(records,0xfc0)
        self.assertFalse(example["known_mask"])
        self.assertEqual(len(example["compatible_with_fixed_orders"]),13)
        self.assertEqual(query(records,0x21f)["compatible_with_fixed_orders"],[[5,6,7]])
        self.assertEqual(query(records,0xf09)["compatible_with_fixed_orders"],[[1,2,4]])
        for mask in (0,0xffff,-1,0x100f3,True,63.0):
            with self.assertRaises(ValueError):
                query(records,mask)

    def test_tpc_counterexample(self):
        row=dict(active_gpcs=list(range(6)), opt_physical_gpc_tpc=[[1,1],[0,0]],reconf_physical_gpc_tpc=[[2,0]])
        with self.assertRaises(ValueError):
            signature(row)

    def test_published_masks(self):
        records=json.loads((ROOT/"experiments/layouts.json").read_bytes())["records"]
        result=analyze(records)
        self.assertEqual(result,json.loads(OUT.read_bytes()))
        self.assertEqual(result["unique_masks"],7)
        self.assertEqual(sum(result["signature_count_histogram"].values()),917)
        self.assertTrue(all(x["compatible"] for x in result["leave_one_mask_out"].values()))
        self.assertEqual(analyze({**records,'dup':records['H']}),result)
