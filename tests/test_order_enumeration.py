"""Independent, offline cross-check of the conditional 12-GPC order model."""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import unittest

from tools import order_model as model


ROOT = Path(__file__).resolve().parents[1] / "experiments"
GROUPS = frozenset(range(12))


def disabled_name(active):
    return f"0x{sum(1 << g for g in GROUPS.difference(active)):03x}"


def read_observations(records):
    """Read physical pairs directly. Never infer a position from its rank."""
    observations = {}
    for row in records.values():
        mask = int(row["group_disable"], 16)
        active = tuple(g for g in range(12) if not mask & (1 << g))
        opt = row["opt_physical_gpc_tpc"]
        rec = row["reconf_physical_gpc_tpc"]
        if (len(active) != 6 or list(active) != row["active_gpcs"]
                or mask != int(disabled_name(active), 16)
                or len(opt) != 2 or len(rec) != 1 or any(t != 0 for g, t in opt + rec)):
            raise ValueError("unexpected physical layout")
        signature = (*sorted(g for g, t in opt), rec[0][0])
        if len(set(signature)) != 3 or not set(signature).issubset(active):
            raise ValueError("invalid physical cut")
        if observations.setdefault(active, signature) != signature:
            raise ValueError("conflicting duplicate mask")
    return observations


def enumerate_orders(observations):
    """Prune by the expected next class in each row, with no precedence graph."""
    rules = [(frozenset(active), {x, y}, {z}) for active, (x, y, z) in observations.items()]

    def extend(prefix, remaining):
        if not remaining:
            yield prefix
            return
        eligible = remaining
        for active, opt, rec in rules:
            # An inactive group consumes no place in this row. Active groups must
            # first consume both OPT slots in either order, then the REC slot.
            required = (opt & remaining) or (rec & remaining)
            if required:
                eligible = eligible - (active - required)
                if not eligible:
                    return
        for g in eligible:
            yield from extend(prefix + (g,), remaining - {g})

    return extend((), GROUPS)


def project(orders, active):
    member = frozenset(active).__contains__
    seen = set()
    for order in orders:
        stream = filter(member, order)
        a, b, c = next(stream), next(stream), next(stream)
        seen.add((a, b, c) if a < b else (b, a, c))
    return sorted(seen)


class OrderEnumerationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        records = json.loads((ROOT / "layouts.json").read_bytes())["records"]
        cls.report = json.loads((ROOT / "order-model.json").read_bytes())
        cls.observed = read_observations(records)
        cls.orders = list(enumerate_orders(cls.observed))

    def test_all_orders_and_forced_pairs(self):
        self.assertEqual(len(self.observed), self.report["unique_masks"])
        self.assertEqual(len(self.orders), self.report["consistent_total_orders"])
        self.assertEqual(len(self.orders), len(set(self.orders)))
        self.assertEqual(tuple(range(12)) in self.orders, self.report["ascending_fits"])
        always = {g: set(GROUPS) for g in GROUPS}
        for order in self.orders:
            self.assertEqual(len(order), 12)
            self.assertEqual(set(order), GROUPS)
            prefix = set()
            for g in order:
                always[g].intersection_update(prefix)
                prefix.add(g)
        self.assertEqual({str(g): sorted(v) for g, v in always.items()}, self.report["always_before"])
        self.assertEqual(sum(map(len, always.values())), self.report["forced_pairs"])

    def test_all_924_exact_signature_sets(self):
        # Only this side of the comparison uses production code.
        pred = model.predecessors(self.observed.items())
        unseen = {}
        for active in combinations(range(12), 6):
            expected = project(self.orders, active)
            self.assertEqual(model.choices(active, pred), expected, disabled_name(active))
            if active in self.observed:
                self.assertEqual(expected, [self.observed[active]])
            else:
                unseen[active] = expected
        self.assertEqual(len(unseen) + len(self.observed), 924)
        self.assertEqual(len(unseen), self.report["unseen"])
        hist = Counter(len(v) for v in unseen.values())
        self.assertEqual({str(n): count for n, count in hist.items()},
                         self.report["signature_count_histogram"])
        self.assertEqual(hist[1], self.report["unseen_unanimous"])
        for key, size in (("high_disagreement_examples", max(hist)), ("unseen_unanimous_examples", 1)):
            examples = self.report[key]
            self.assertEqual(len(examples), min(3, hist[size]))
            for example in examples:
                active = tuple(example["active"])
                self.assertEqual(example["disabled_mask"], disabled_name(active))
                self.assertEqual(example["ascending"], list(active[:3]))
                self.assertEqual(len(unseen[active]), size)
                self.assertEqual(example["compatible_signatures"], [list(s) for s in unseen[active]])

    def test_leave_one_distinct_mask_out(self):
        actual = {}
        for active, observed in self.observed.items():
            train = self.observed.copy()
            del train[active]
            orders = list(enumerate_orders(train))
            expected = project(orders, active)
            choices = model.choices(active, model.predecessors(train.items()))
            self.assertEqual(choices, expected, disabled_name(active))
            actual[disabled_name(active)] = dict(
                active=list(active), observed=list(observed), orders=len(orders),
                possible_triples=len(expected), compatible=observed in expected,
                uniquely_implied=expected == [observed])
        self.assertEqual(actual, self.report["leave_one_mask_out"])
        self.assertEqual(sum(r["uniquely_implied"] for r in actual.values()),
                         self.report["unique_holdouts"])


if __name__ == "__main__":
    unittest.main()
