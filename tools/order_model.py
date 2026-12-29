"""Can one fixed GPC priority order explain the observed positions? Offline only."""
import argparse
from collections import Counter
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments/order-model.json"
N = 12

def signature(row):
    enabled = tuple(row["active_gpcs"])
    opt = row["opt_physical_gpc_tpc"]
    rec = row["reconf_physical_gpc_tpc"]
    if len(enabled) != 6 or tuple(sorted(set(enabled))) != enabled or not set(enabled) <= set(range(N)):
        raise ValueError("requires six distinct, sorted physical groups")
    if len(opt) != 2 or len(rec) != 1 or any(t != 0 for g,t in opt + rec):
        raise ValueError("the TPC0-only model does not apply")
    x, y = sorted(g for g,t in opt)
    z = rec[0][0]
    if len({x,y,z}) != 3 or not {x,y,z} <= set(enabled):
        raise ValueError("invalid individual positions")
    return enabled, (x,y,z)

def predecessors(observations, size=N):
    """The two OPT members are interchangeable. Each precedes REC, which precedes the rest."""
    pred = [0] * size
    for active, (x,y,z) in observations:
        pred[z] |= (1 << x) | (1 << y)
        for g in set(active) - {x,y,z}:
            pred[g] |= 1 << z
    for mid in range(size):
        for g in range(size):
            if pred[g] & (1 << mid):
                pred[g] |= pred[mid]
    if any(p & (1 << g) for g,p in enumerate(pred)):
        raise ValueError("no common fixed priority order")
    return tuple(pred)

def order_count(pred):
    @lru_cache(None)
    def prefixes(remaining):
        if not remaining:
            return 1
        return sum(prefixes(remaining ^ (1 << g)) for g,deps in enumerate(pred)
                   if remaining & (1 << g) and not remaining & deps)
    return prefixes((1 << len(pred)) - 1)

def choices(active, pred):
    # Use the transitive closure BEFORE projecting. A precedence through an absent
    # member still constrains the projected order. Any extension of this induced
    # partial order can be extended to an order of all the groups.
    selected = set()
    mask = sum(1 << g for g in active)
    def visit(remaining, prefix):
        if len(prefix) == 3:
            selected.add((*sorted(prefix[:2]), prefix[2]))
            return
        for g in active:
            if (1 << g) & remaining and not pred[g] & remaining:
                visit(remaining ^ (1 << g), (*prefix,g))
    visit(mask, ())
    return sorted(selected)

def analyze(records):
    cases = {}
    for key, row in records.items():
        active,mark = signature(row)
        mask = sum(1 << g for g in range(N) if g not in active)
        if int(row["group_disable"],16) != mask:
            raise ValueError("mask and positions disagree")
        if active in cases and cases[active] != mark:
            raise ValueError("two incompatible observations at one mask")
        cases[active] = mark
    pred = predecessors(cases.items())
    def name(gs):
        return f"0x{4095-sum(1 << g for g in gs):03x}"
    holdout = {}
    for active,mark in sorted(cases.items()):
        train = [(a,m) for a,m in cases.items() if a != active]
        deps = predecessors(train)
        options = choices(active,deps)
        holdout[name(active)] = dict(active=list(active), observed=list(mark), orders=order_count(deps),
                                     possible_triples=len(options), compatible=mark in options,
                                     uniquely_implied=options==[mark])
    unseen = {gs: choices(gs, pred) for gs in combinations(range(N),6) if gs not in cases}
    hist = Counter(map(len,unseen.values()))
    def exemplar(gs):
        return dict(disabled_mask=name(gs), active=list(gs),
                    ascending=list(gs[:3]), compatible_signatures=[list(opt) for opt in unseen[gs]])
    return dict(scope="Conditional model only. Each pre-state has two unordered OPT and one REC group at TPC0. "
                      "One shared hypothetical priority order, with disabled groups omitted. No sampling probabilities.",
                unique_masks=len(cases), ascending_fits=all(gs[:3]==m for gs,m in cases.items()),
                consistent_total_orders=order_count(pred),
                forced_pairs=sum(p.bit_count() for p in pred),
                always_before={str(g):[k for k in range(N) if p & (1 << k)] for g,p in enumerate(pred)},
                leave_one_mask_out=holdout,
                unique_holdouts=sum(x["uniquely_implied"] for x in holdout.values()),
                unseen=len(unseen),
                signature_count_histogram={str(k):v for k,v in sorted(hist.items())},
                unseen_unanimous=hist[1],
                high_disagreement_examples=[exemplar(gs) for gs in sorted(unseen,key=lambda g:(-len(unseen[g]),g))[:3]],
                unseen_unanimous_examples=[exemplar(gs) for gs in unseen if len(unseen[gs])==1][:3])

def query(records, mask):
    if type(mask) is not int or not 0 <= mask < (1 << 12) or mask.bit_count() != 6:
        raise ValueError("supply a 12-bit disable mask with exactly six disabled groups")
    observations = {signature(row) for row in records.values()}
    active = tuple(g for g in range(12) if not (mask >> g) & 1)
    preds = predecessors(observations)
    options = choices(active,preds)
    return dict(mask=f"0x{mask:03x}", active_gpcs=list(active),
                known_mask=any(gs==active for gs,_ in observations),
                scope="Hypothetical locations at TPC0 only. First two GPCs unordered OPT, third REC.",
                ascending_prediction=list(active[:3]),
                compatible_with_fixed_orders=[list(x) for x in options])

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    group=ap.add_mutually_exclusive_group()
    group.add_argument("--check",action="store_true")
    group.add_argument("--mask",type=lambda s:int(s,0),help="Compare hypothetical predictions for a 6-off GPC mask")
    args=ap.parse_args()
    records=json.loads((ROOT/"experiments/layouts.json").read_bytes())["records"]
    if args.mask is not None:
        try:
            print(json.dumps(query(records,args.mask),indent=2))
        except ValueError as exc:
            ap.error(str(exc))
        return
    report=analyze(records)
    encoded=(json.dumps(report,indent=2)+"\n").encode()
    if args.check:
        if encoded != OUT.read_bytes():
            raise SystemExit("order-model.json differs from replay")
    else:
        OUT.write_bytes(encoded)
    print("Consistent orders", report["consistent_total_orders"], "unanimous unseen masks",
          report["unseen_unanimous"], "out of", report["unseen"])

if __name__=="__main__":
    main()
