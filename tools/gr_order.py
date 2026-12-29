"""Test diagnostic order assumptions and enumerate count-only AD102 alternatives."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'experiments/gr-order.json'


def read(path):
    return json.loads((ROOT/path).read_bytes())


def check(condition, message):
    if not condition:
        raise ValueError(message)


def reconcile(gr, active):
    check(gr and len(gr) == len(active), 'incomplete coverage')
    check(all(type(v) is int and 0 <= v <= 6 for v in [*gr, *active]), 'count outside profile')
    ordered, grouped = gr == active, sorted(gr) == sorted(active)
    return dict(total_matches=sum(gr) == sum(active), positional_match=ordered,
                ascending_model_match=gr == sorted(active), same_multiset=grouped,
                mismatch_rows=[[i, a, b] for i, (a, b) in enumerate(zip(gr, active)) if a != b],
                count_preserving_bijections=math.prod(math.factorial(k) for k in Counter(gr).values())
                if grouped else 0)


def analyze(sample):
    widths = sample['widths']
    mask = sample['stat_gpc']
    status = sample['status']
    units = sample['units_words']
    check(len(widths) == len(status) and type(mask) is int and 0 <= mask < 65536, 'invalid geometry')
    check(all(type(v) is int and v in (4, 6) for v in widths) and
          all(type(x) is int and 0 <= x < 64 for x in status), 'mask width')
    slots = [i for i in range(len(status)) if not (mask >> i) & 1]
    active = [widths[i] - (status[i] & ((1 << widths[i])-1)).bit_count() for i in slots]
    check(all(type(w) is int and 0 <= w < 0x80000000 for w in units), 'unsupported or unreadable word')
    gr = [w & 31 for w in units]
    check(gr == sample['printed_tpc_counts'], 'printed counts disagree')
    comparison = reconcile(gr, active)
    if 'reported_warnings' in sample:
        # The warning prints the mapped STATUS slot, not the dense row index.
        mapped = [[slots[i], a, b] for i, a, b in comparison['mismatch_rows']]
        check(mapped == sample['reported_warnings'], 'reported warning differs')
    return dict(arch=sample['arch'], enabled_slots=slots, status_counts=active, gr_counts=gr,
                **comparison)


def alternatives(profile, blocked):
    """Forward model only. Every input is an explicit one-TPC gain at a five-count row."""
    start = profile['status_counts']
    slots = profile['enabled_slots']
    check(start == [5, 5, 5, 6, 6, 6] and set(slots[:3]) == set(blocked), 'unexpected AD102 baseline')
    out = []
    for pos, slot in enumerate(slots[:3]):
        after = start.copy()
        after[pos] += 1
        out.append(dict(hypothetical_gain_slot=slot, baseline_class=blocked[slot],
                        slot_order=after, increasing_order=sorted(after),
                        sorted_count_bijections=reconcile(sorted(after), after)['count_preserving_bijections']))
    return out


def build():
    public = [analyze(s) for s in read('references/community/gr-order.json')]
    history = read('experiments/gr-history.json')['snapshot']['gr']
    local = analyze(dict(**history, arch='AD102 H', widths=[6]*12))
    actual = read('experiments/affinity-bound.json')['summary']['affinity_counts_tpc']
    check(actual == list(map(list, enumerate(local['gr_counts']))), 'historical and new vector differ')
    # The label hypotheses are tied to specific archival captures, never a live physical assignment.
    layouts = {}
    for name, expected_mask in [('local-history', 0x21f), ('screenshot', 0x03f)]:
        block = read(f'experiments/{name}.json')['blocks'][0]
        check(not block['issues'] and sum(1 << s for s in block['whole_gpcs']) == expected_mask,
              'unexpected historical layout')
        active = [r for r in block['rows'] if not r['whole_disabled']]
        candidate = dict(enabled_slots=[r['gpc'] for r in active],
                         status_counts=[r['active_tpc'] for r in active])
        classes = {r['gpc']: kind for r in active for kind in ('OPT', 'RECONF')
                   if f"GPC{r['gpc']}.TPC0" in block[kind.lower()+'_only']}
        check(sorted(classes.values()) == ['OPT','OPT','RECONF'], 'baseline classification')
        layouts[name] = alternatives(candidate, classes)
    outcomes = [v for rows in layouts.values() for v in rows]
    return dict(field=public, local=local, hypothetical=layouts,
                scenarios=len(outcomes), distinct_slot_order=len({tuple(d['slot_order']) for d in outcomes}),
                distinct_increasing_order=len({tuple(d['increasing_order']) for d in outcomes}),
                observed_gain=False, identified_location=None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--record', action='store_true')
    p.add_argument('--check', action='store_true')
    a = p.parse_args()
    actual = build()
    if a.record:
        with TARGET.open('x', encoding='utf8', newline='\n') as f:
            json.dump(actual, f, indent=2)
            f.write('\n')
    check(actual == json.loads(TARGET.read_bytes()), 'order evidence differs')
    print('Warnings by architecture', {r['arch']:len(r['mismatch_rows']) for r in actual['field']})
    print('Hypothetical cases', actual['scenarios'], 'sorted outcomes', actual['distinct_increasing_order'])


if __name__ == '__main__':
    main()
