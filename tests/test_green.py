"""Synthetic disagreement controls and replay of the four redacted observations."""
import copy
import json
import unittest

from tools.replay_green import OUT, analyze_run, indices, pooled_pairs, summarize


class Green(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(OUT.read_bytes())

    def rows(self,mode):
        return copy.deepcopy(self.data["runs"][mode]["observations"])

    def test_bit_order_and_unsigned(self):
        self.assertEqual(indices([0x80000003,1]),{0,1,31,32})
        for bad in ([],[0]*33,[True],[-1],[1<<32],["1"]):
            with self.assertRaises(ValueError):
                indices(bad)

    def test_summary(self):
        r=summarize(self.data["runs"])
        self.assertEqual(r,self.data["summary"])
        self.assertEqual((r["launches"],r["samples"],r["selected_samples"]),(113,1728512,1204224))
        self.assertEqual(r["sm_div_two_disagreements"],32)
        self.assertEqual(r["pooled_sm_counts"],[30,32,36,36,34,32])
        self.assertEqual({k["logical_tpc"] for k in r["rows"]},set(range(33)))
        self.assertIsNone(r["physical_gpc_tpc"])
        self.assertFalse(r["confirmed_recovery"])

    def test_join_not_buffer_position(self):
        rows=self.rows("trace")
        a=analyze_run("trace",rows)
        shuffled=[r for r in rows if "activity" not in r]+[r for r in reversed(rows) if "activity" in r]
        self.assertEqual(a,analyze_run("trace",shuffled))
        self.assertEqual(a["pairs"][0],{30,31})
        self.assertEqual(a["pairs"][15],{0,1})

    def test_no_trace_does_not_impute_tpc_ids(self):
        result=analyze_run("plain",self.rows("plain"))
        self.assertEqual(result["pairs"],{})
        self.assertEqual(len(result["sm_by_part"]),33)

    def test_reject_duplicate_context_or_mask(self):
        for key in ("activity","logical_mask"):
            rows=self.rows("trace")
            aa=[r for r in rows if "activity" in r]
            aa[0][key]=aa[1][key]
            with self.assertRaises(ValueError):
                analyze_run("trace",rows)

    def test_missing_or_inconsistent_activity(self):
        for key in ("errors","dropped","records"):
            rows=self.rows("pooled")
            stats=next(r for r in rows if "records" in r)
            stats[key]+=1
            with self.assertRaises(ValueError):
                analyze_run("pooled",rows)

    def test_lane_and_histogram_failures(self):
        for key in ("errors","index_errors","migrations","threads","seed","hist"):
            rows=self.rows("reverse")
            launch=next(r for r in rows if r.get("partition")==12)
            if key=="hist":
                launch["hist"][0][1]-=1
            else:
                launch[key]+=1
            with self.assertRaises(ValueError):
                analyze_run("reverse",rows)

    def test_corrupted_but_still_one_hot_permutation(self):
        runs=copy.deepcopy(self.data["runs"])
        aa=[r for r in runs["trace"]["observations"] if "activity" in r]
        aa[0]["logical_mask"],aa[1]["logical_mask"]=aa[1]["logical_mask"],aa[0]["logical_mask"]
        # A count-only test would accept this permutation.
        self.assertEqual(len(analyze_run("trace",runs["trace"]["observations"])["pairs"]),33)
        with self.assertRaises(ValueError):
            summarize(runs)

    def test_pool_decoding_without_partition_sequence(self):
        # Sparse SM labels and a different permutation of TPC labels.
        original={50+(11*i)%37:{200+3*i,201+3*i} for i in range(33)}
        pools=[]
        for bit in range(6):
            selected={t for i,t in enumerate(original) if (i+1)&(1<<bit)}
            pools.append((set().union(*(original[t] for t in selected)),selected))
        self.assertEqual(pooled_pairs(pools[::-1])[0],original)
        pools[-1][0].pop()
        with self.assertRaises(ValueError):
            pooled_pairs(pools)
