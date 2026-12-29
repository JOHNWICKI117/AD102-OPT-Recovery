"""Offline countermodels for the six published SM-order tables.

L ranks enabled positions into local k. U orders visits within a group.
Each is one six-position permutation shared across all widths, filtered by
the observed mask. Neither permutation is a measured physical association.
Group interleaving and virtual IDs are scored as separate hypotheses.
"""
import argparse
from itertools import combinations, permutations
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BITS = tuple(range(6))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def samples():
    """Read only public numerical projections. The 575 tables lack virtual IDs."""
    extra = read('references/community/pes-order.json')
    raw = (read('references/community/grfs-order.json') +
           read('references/community/boot-order.json') + [extra[-1]])
    masks = {r['arch']: r['active'] for r in read('experiments/rank-predictions.json')['cases']}
    masks['GA106'] = read('experiments/ga106-predictions.json')['measured']['active']
    check(len(raw) == len(extra) == 6, 'six projections required')
    for r, supplement in zip(raw, extra):
        arch = r['arch']
        check(arch == supplement['arch'], 'projection order')
        active = tuple(masks.get(arch, r.get('tpc_masks')))
        pairs = tuple(map(tuple, r['pair_coordinates']))
        virtual, pes = supplement['virtual'], tuple(supplement['tpc_to_pes'])
        check(all(0 < m < 1 << len(pes) for m in active), 'invalid width')
        check(sorted(pairs) == [(g, k) for g, m in enumerate(active)
                                for k in range(m.bit_count())], 'incomplete coordinates')
        check(virtual is None or len(virtual) == len(pairs), 'virtual coverage')
        yield arch, active, pairs, pes, virtual


def keep(order, mask):
    return tuple(b for b in order if mask >> b & 1)


def local(mask, labels, visits):
    bits = keep(labels, mask)
    return tuple(bits.index(b) for b in keep(visits, mask))


def constraints(records):
    sequences = {}
    for _, masks, pairs, _, _ in records:
        for i, m in enumerate(masks):
            seq = tuple(k for g, k in pairs if g == i)
            check(sequences.setdefault(m, seq) == seq, 'same mask with conflicting orders')
    return sequences


def solutions(sequences):
    """A full group fixes U uniquely for each L, reducing 720² trials to 720."""
    check(sorted(sequences[63]) == list(BITS), 'need a complete six-member order')
    for labels in permutations(BITS):
        visits = tuple(labels[k] for k in sequences[63])
        if all(local(m, labels, visits) == seq for m, seq in sequences.items()):
            yield labels, visits


def weave(queues, mode):
    ids = range(len(queues))
    if mode == 'rotate':
        first = max(ids, key=lambda i: len(queues[i]))
        ids = sorted(ids, key=lambda i: (i - first) % len(queues))
    elif mode == 'longest':
        ids = sorted(ids, key=lambda i: -len(queues[i]))
    else:
        check(mode == 'natural', 'unknown ordering')
    return tuple(queues[i][t] for t in range(max(map(len, queues)))
                 for i in ids if t < len(queues[i]))


def interleave(masks, labels, visits, mode):
    """Round-robin filtered queues versus a shared plane followed by ascending g."""
    if mode == 'plane':
        return tuple((g, keep(labels, m).index(b)) for b in visits
                     for g, m in enumerate(masks) if m >> b & 1)
    streams = [[(g, k) for k in local(m, labels, visits)] for g, m in enumerate(masks)]
    return weave(streams, mode)


def pes_bits(mask, pes, members, mode):
    queues = [[] for _ in range(max(pes) + 1)]
    for b in keep(members, mask):
        queues[pes[b]].append(b)
    return weave(queues, mode)


def virtual_errors(record, labels, members):
    """Score v by observed (g,k), independently of U and outer weaving.

    Assume PES labels index bit positions. Order members inside each PES
    either by k (members=L) or by bit number (members=BITS).
    """
    _, masks, pairs, pes, actual = record
    if actual is None:
        return None
    virtual = [pes_bits(m, pes, members, 'natural') for m in masks]
    return sum(virtual[g].index(keep(labels, masks[g])[k]) != v
               for (g, k), v in zip(pairs, actual))


def signatures(mask, candidates):
    """Fixed L/U models, then ascending-k PES rotate and longest. No outer order."""
    check(0 < mask <= 63, 'six-bit mask required')
    base = tuple(local(mask, *model) for model in candidates)
    return base + tuple(local(mask, BITS, pes_bits(mask, (0, 0, 1, 1, 2, 2), BITS, mode))
                        for mode in ('rotate', 'longest'))


def probes(seqs):
    """All minimum subsets of within-group visit indices separating the models."""
    for n in range(1, len(seqs[0]) + 1):
        hits = [idx for idx in combinations(range(len(seqs[0])), n)
                if len({tuple(s[i] for i in idx) for s in seqs}) == len(seqs)]
        if hits:
            return hits
    return []


def digits(seq):
    return ''.join(map(str, seq))


NAMES = ('fixed-1', 'fixed-2', 'rotate', 'longest')


def grid_predictions(report, candidates):
    """64-TPC forecasts under the assumed GR-to-logical row convention.

    Keep every assignment of the two short masks. The outer visit order is
    the same for longest-first and rotate on these specific group sizes.
    """
    check(report['arch'] == 'AD102' and report['widths'] == [6]*12, 'expected AD102')
    active = [63 ^ v for i, v in enumerate(report['status']) if not report['stat_gpc'] >> i & 1]
    short = sorted(m for m in active if m.bit_count() == 5)
    counts = report['printed_tpc_counts']
    check(counts == sorted(m.bit_count() for m in active) == [5]*2 + [6]*9, '4090 profile')
    assignments = set(permutations(short))
    variants = [set() for _ in NAMES]
    for first in assignments:
        streams = [signatures(m, candidates) for m in first + (63,)*9]
        for model in range(len(NAMES)):
            queues = [tuple((g, k) for k in row[model]) for g, row in enumerate(streams)]
            pred = weave(queues, 'rotate')
            check(pred == weave(queues, 'longest'), 'outer order disagreement')
            variants[model].add(tuple(k for g, k in pred))
    return variants


def match(grids, observations):
    """Match a set of local k values at global q positions, with one consistent assignment."""
    check(all(type(q) is int and 0 <= q < 64 and type(k) is int and 0 <= k < 6
              for q, k in observations.items()), 'invalid coordinate')
    return [name for name, family in zip(NAMES, grids)
            if any(all(seq[q] == k for q, k in observations.items()) for seq in family)]


def minimum_global(grids):
    """Find every minimum separating subset, testing all 64 positions."""
    if any(left & right for left, right in combinations(grids, 2)):
        return []
    indices = [q for q in range(64) if len({s[q] for grid in grids for s in grid}) > 1]
    for n in range(1, len(indices)+1):
        successes = []
        for qs in combinations(indices, n):
            options = [{tuple(s[q] for q in qs) for s in family} for family in grids]
            if all(a.isdisjoint(b) for a, b in combinations(options, 2)):
                successes.append(qs)
        if successes:
            return successes
    raise AssertionError('disjoint grids must be separable')


def profiles(candidates):
    cases = {r['source'].split('-')[-1]: grid_predictions(r, candidates)
             for r in read('references/community/gr-ids.json')
             if r['arch'] == 'AD102' and sum(r['printed_tpc_counts']) == 64}
    check(set(cases) == {'8156510705', '8174393917', '8159115112'}, 'expected three profiles')
    return cases


def replay():
    records = list(samples())
    check([r[0] for r in records] == ['AD104', 'GA104', 'TU116', 'GA102', 'AD102', 'GA106'],
          'source set')
    sequences = constraints(records)
    candidates = list(solutions(sequences))
    names = [(digits(l), digits(u)) for l, u in candidates]
    check(names == [('013245', '034125'), ('031245', '014325')], 'shared permutations')
    check(sum(len(r[2]) for r in records) == 172 and
          sum(len(r[4] or []) for r in records) == 67, 'pair coverage')
    scores = {}
    for (labels, visits), name in zip(candidates, names):
        outer = {}
        for mode in ('rotate', 'longest', 'plane'):
            errors = []
            for _, masks, pairs, _, _ in records:
                pred = interleave(masks, labels, visits, mode)
                check(len(pred) == len(pairs), 'interleave length')
                errors.append(sum(a != b for a, b in zip(pred, pairs)))
            check(errors == [0] * 5 + [12 if mode == 'plane' else 0], 'outer errors')
            outer[mode] = sum(errors)
        v = tuple(sum(virtual_errors(r, labels, members) or 0 for r in records)
                  for members in (labels, BITS))
        scores['/'.join(name)] = dict(outer=outer, virtual_k_bit=v)
    check([s['virtual_k_bit'] for s in scores.values()] == [(0, 28), (30, 44)], 'virtual scores')
    rows = {m: signatures(m, candidates) for m in range(1, 64)}
    separate = [m for m, s in rows.items() if set(s[:2]).isdisjoint(s[2:])]
    four = {hex(m): (list(map(digits, seqs)), probes(seqs)) for m, seqs in rows.items()
            if len(set(seqs)) == 4}
    check(len(separate) == 23 and list(four) == ['0x1d', '0x37'], 'mask survey')
    check(all(choices and all(len(idx) == 2 for idx in choices)
              for _, choices in four.values()), 'probe sizes')
    # Conditional on k-ordered PES members for v, only the first fixed pair
    # remains alongside both PES models. One k can now distinguish all three.
    viable = [i for i, r in enumerate(scores.values()) if r['virtual_k_bit'][0] == 0] + [2, 3]
    third = tuple(rows[0x37][i][2] for i in viable)
    check(third == (1, 3, 2), 'conditional third visit')
    grids = profiles(candidates)
    best = {key: minimum_global(values) for key, values in grids.items()}
    check(best == {'8156510705': [(20, 21)], '8174393917': [], '8159115112': []},
          'unexpected mask discrimination')
    gap = [[b for b in BITS if digits(rows[63 ^ (1 << b)][j]) == '13024']
           for j in range(4)]
    check(gap == [[0], [0], [0, 1], [0, 1]], 'local gap predictions')
    return dict(scores=scores, disjoint_masks=len(separate), four_way=four,
                third_visit_0x37_if_k_ordered_virtual=third, global_probes=best,
                gaps_for_13024=gap)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--ranks', type=int, nargs=2, metavar=('K20', 'K21'),
                        help='classify a pair of local ranks for the 0x37 + 0x3b profile only')
    args = parser.parse_args()
    print('Conditional order comparisons', replay())
    if args.ranks is not None:
        fits = list(solutions(constraints(list(samples()))))
        print('Compatible models', match(profiles(fits)['8156510705'], dict(zip((20, 21), args.ranks))))
