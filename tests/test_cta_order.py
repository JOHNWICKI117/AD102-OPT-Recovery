"""Independent arithmetic and counterexamples for the one-warp index observations."""
from collections import Counter
import unittest

from tools import cta_order as c


class IndexTests(unittest.TestCase):
    def test_formula_and_unmeasured_extension(self):
        for m in (1, 33, 34):
            pattern = c.cycle(range(m))
            self.assertEqual(len(pattern), 6*m)
            self.assertEqual(pattern, bytes(2*((i//3) % m) + (i//(3*m)) % 2 for i in range(6*m)))
        a, b = c.cycle(range(33)), c.cycle(range(34))
        self.assertEqual(a[:99], b[:99])
        self.assertEqual((a[99], b[99]), (1, 66))
        self.assertEqual(c.cycle([17]), bytes([34, 34, 34, 35, 35, 35]))
        for qs in ([], [33, 33], [3, 1], [False], [-1], [128]):
            with self.assertRaises(ValueError):
                c.cycle(qs)

    def test_pairing_uses_membership_without_numeric_adjacency(self):
        labels = {19: [90, 2], 14: [51, 86]}
        seq = [90]*3 + [51]*3 + [2]*3 + [86]*3
        self.assertEqual(c.partner_lags(seq, labels), [6])
        seq[1], seq[4] = seq[4], seq[1]
        self.assertEqual(c.partner_lags(seq, labels), [])
        with self.assertRaises(ValueError):
            c.partner_lags(seq, {19: [90, 2], 14: [51, 2]})

    def test_bins_include_last_partial_period(self):
        stream = bytearray(c.cycle([4])*2 + bytes([9, 8]))
        stream[6], stream[10] = 9, 8
        report = c.score(stream, [4])
        self.assertEqual(report['prefix'], 6)
        self.assertEqual(report['first_observed'], 9)
        self.assertEqual(report['errors_by_period'], [0, 2, 1])
        self.assertEqual(report['control_errors'][0], report['control_errors'][1])
        with self.assertRaises(ValueError):
            c.score(stream, [5])

    def test_replica_tail_without_the_load_algorithm(self):
        first = (c.cycle(c.ALL)*7)[:1338]
        evens, odds = list(range(0, 66, 2)), list(range(1, 66, 2))
        doubles = bytes(s for s in (odds[17:]*2 + [0]) for _ in range(2))
        singles = bytes((evens[1:] + odds[:17]) + (evens[1:] + odds) + evens[:18])
        full = first + doubles + singles
        self.assertEqual(len(full), 1536)
        self.assertEqual(Counter(Counter(full).values()), {23: 48, 24: 18})
        self.assertEqual(c.balanced(c.ALL, 1536), (full, [446, 33, 132]))
        self.assertEqual(c.digest(full), 'e528f651c44414d3aca7ddf22bfd2405d20993f45e81071d8d532dcbb5ae2eca')
        self.assertEqual(c.score(full, c.ALL)['errors_by_period'], [0]*6 + [45, 147])

    def test_bad_witness_or_omitted_tail(self):
        row = c.read('cta-order')['clock_runs']['4096'][0]
        for fields in (dict(prefix=1583), dict(first_observed=0), dict(prefix_sha256='0'*64),
                       dict(errors_by_period=row['errors_by_period'][:-1])):
            with self.assertRaises(ValueError):
                c.validate_clock({**row, **fields}, 4096)

    def test_math_transfer(self):
        reports, identical = c.arithmetic()
        self.assertEqual(identical, 0)
        for name, n in [('partition-math', 3440), ('partition-precision', 3426)]:
            t = reports[name]
            self.assertEqual((t['pass_6'], t['pass_48'], t['errors_48']), (33, 33, 0))
            self.assertEqual(t['all_errors'], n)

    def test_reject_bad_arithmetic_projection(self):
        data = c.read('partition-math')
        pairs = {r['logical_tpc']: r['sm_ids'] for r in c.read('green-map')['summary']['rows']}
        data['groups'][0]['upper_sm_bits'] = '00'*32
        with self.assertRaises(ValueError):
            c.arithmetic_streams(data, pairs)

    def test_archived_totals(self):
        result = c.replay()
        t = list(result['totals'].values())
        self.assertEqual(sum(r['launches'] for r in t), 62)
        self.assertEqual(sum(r['blocks'] for r in t), 91392)
        self.assertEqual(sum(r['first_period_errors'] for r in t), 0)
        self.assertEqual(sum(r['all_errors'] for r in t), 46201)
        self.assertEqual([sum(r['control_errors'][k][0] for r in t) for k in (0, 1)], [5750, 5692])
        self.assertEqual(result['unselected_clock_positions'], 3168)
        self.assertIsNone(result['physical_gpc_numbers'])
        self.assertIs(result['confirmed_recovery'], False)
