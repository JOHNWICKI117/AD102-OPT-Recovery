"""Conditional q changes for the two existing 33-to-34 AD102 records. No hardware access."""
import argparse
from collections import Counter
from itertools import permutations

if __package__:
    from .gr_order import read, check
    from .scg_order import models
    from .tpc_rank import enabled
else:
    from gr_order import read, check
    from scg_order import models
    from tpc_rank import enabled


def stages():
    records = read('references/community/gr-ids.json')
    for name, ids in [('A', ('8154116116', '8155594357')), ('C', ('8189344115',))]:
        cases = {}
        for r in records:
            if r['source'].split('-')[-1] not in ids:
                continue
            check(r['arch'] == 'AD102' and r['widths'] == [6]*12 and len(r['status']) == 12,
                  'expected full AD102 view')
            counts = tuple(r['printed_tpc_counts'])
            active = {s: 63 ^ v for s, v in enumerate(r['status']) if not r['stat_gpc'] & (1 << s)}
            check(counts == tuple(sorted(v.bit_count() for v in active.values())), 'GR counts')
            check(counts not in cases or cases[counts] == active, 'ambiguous repeated stage')
            cases[counts] = active
        check(sorted(cases) == [(5, 5, 5, 6, 6, 6), (5, 5, 6, 6, 6, 6)], 'missing stage')
        yield name, *(cases[k] for k in sorted(cases))


def assignments(active):
    """All count-compatible logical-to-slot bijections and their physical-to-q projections."""
    masks = sorted(active.values())
    check(all(x in (62, 63) for x in masks), 'requires bit-zero gaps and full rows')
    orders = models(masks)
    order = orders['rotate']
    check(all(orders[k] == order for k in ('longest', 'first', 'virtual')), 'model disagreement')
    physical = [(g, enabled(masks[g])[k]) for g, k in order]
    result = {}
    for slots in permutations(active):
        if [active[s] for s in slots] == masks:
            result[slots] = {(slots[g], p): q for q, (g, p) in enumerate(physical)}
    return result


def compare(before, after):
    check(set(before) == set(after) and len(before) == 6, 'slot coverage')
    changed = [s for s in before if before[s] != after[s]]
    check(len(changed) == 1, 'expected one change')
    s = changed[0]
    check((before[s], after[s]) == (62, 63), 'requires bit-zero transition')
    left, right = assignments(before), assignments(after)
    check((len(left), len(right)) == (36, 48), 'assignment count')
    new, unchanged, shifts = Counter(), Counter(), Counter()
    fixed = 0
    for old_slots, old in left.items():
        for new_slots, now in right.items():
            new[now[s, 0]] += 1
            deltas = {position: now[position] - q for position, q in old.items()}
            unchanged[sum(d == 0 for d in deltas.values())] += 1
            local = {d for (slot, p), d in deltas.items() if slot == s}
            check(len(local) == 1, 'different shifts in the enlarged group')
            shifts[local.pop()] += 1
            if old_slots == new_slots:
                fixed += 1
                check(now[s, 0] == 0 and set(deltas.values()) == {1}, 'fixed mapping')
    return dict(slot=s, new=dict(sorted(new.items())), fixed=fixed,
                unchanged=dict(sorted(unchanged.items())), shifts=dict(sorted(shifts.items())))


def replay():
    results = {name: compare(before, after) for name, before, after in stages()}
    for name, slot in [('A', 8), ('C', 6)]:
        r = results[name]
        check(r['slot'] == slot and r['fixed'] == 12, 'wrong slot or matching count')
        check(r['new'] == {q: 432 for q in range(4)}, 'new q')
        check((min(r['unchanged']), max(r['unchanged'])) == (0, 28), 'q retention')
        check(r['shifts'] == dict(enumerate((144, 288, 432, 432, 288, 144), 1)), 'shifts')
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.parse_args()
    print('Model predictions only', replay())
