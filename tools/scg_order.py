"""Offline comparison of TPC order using the published SCG score. See research/scg-order.md."""
import argparse
from collections import Counter
from itertools import combinations

if __package__:
    from .gr_order import check, read
    from .pes_order import grouped, positions, EVIDENCE, GA106
    from .tpc_rank import enabled
    from .tpc_rank_check import TEXT, BOOTS, PREDICTIONS, observation
else:
    from gr_order import check, read
    from pes_order import grouped, positions, EVIDENCE, GA106
    from tpc_rank import enabled
    from tpc_rank_check import TEXT, BOOTS, PREDICTIONS, observation

AD = (0, 0, 1, 1, 2, 2)
SCANS = ('first', 'last', 'virtual')


def score(initial, remaining, pes_left, pes_total):
    """The three fixed-point fields ordered by significance. No floating point."""
    peak = max(remaining)
    if not peak:
        return (0, 0, 0)
    n = len(initial)
    mean = (512 * sum(remaining)) // n
    imbalance = sum(abs(512 * v - mean) for v in remaining) // n // peak
    return (min(512 * v // cap for v, cap in zip(remaining, initial)),
            512 * pes_left // pes_total, 512 - imbalance)


def scg(masks, t2p=AD, scan='first'):
    """One result per TPC. Infer PES membership before compressing active bits."""
    check(scan in SCANS and 1 <= len(masks) <= 12, 'scan or group count')
    check(4 <= len(t2p) <= 6 and all(type(p) is int and 0 <= p < 3 for p in t2p),
          'invalid position map')
    members = {}
    sizes = Counter()
    for g, mask in enumerate(masks):
        for k, bit in enumerate(enabled(mask)):
            check(bit < len(t2p), 'mask exceeds position map')
            pes = (g, t2p[bit])
            # Member ordinal and PES label define a natural round-robin scan.
            members[g, k] = (pes, sizes[pes])
            sizes[pes] += 1

    caps = [m.bit_count() for m in masks]
    counts = caps.copy()
    total = len(sizes)
    pairs, ties = [], []
    while members:
        # A candidate affects the score via its group and whether it is
        # the last TPC on a PES. Its own rank only affects tie resolution.
        priorities = {}
        for (g, k), (pes, ordinal) in members.items():
            after = counts.copy()
            after[g] -= 1
            priorities[g, k] = score(caps, after, len(sizes) - (sizes[pes] == 1), total)
        best = max(priorities.values())
        equal = [pair for pair, value in priorities.items() if value == best]
        ties.append(len(equal))
        if scan == 'virtual':
            g, k = min(equal, key=lambda t: (t[0], members[t][1], members[t][0][1]))
        else:
            g, k = (min if scan == 'first' else max)(equal)
        pairs.append([g, k])
        counts[g] -= 1
        pes, _ = members.pop((g, k))
        sizes[pes] -= 1
        if sizes[pes] == 0:
            del sizes[pes]
    return pairs, ties


def examples():
    extra = read(EVIDENCE)
    fixed = {s['arch']: s['active'] for s in read(PREDICTIONS)['cases']}
    for s, row in zip(read(TEXT) + read(BOOTS), extra[:-1]):
        arch = s['arch']
        check(arch == row['arch'], 'wrong PES record')
        yield arch, fixed.get(arch, s.get('tpc_masks')), row['tpc_to_pes'], s['pair_coordinates']
    yield 'GA106', read(GA106)['measured']['active'], extra[-1]['tpc_to_pes'], extra[-1]['pair_coordinates']
    check(list(AD) == extra[4]['tpc_to_pes'], 'missing AD102 reference')
    yield 'local-proxy', [62, 62, 62, 63, 63, 63], AD, observation()


def models(masks, t2p=AD):
    return {**{mode: grouped(masks, t2p, mode)[0] for mode in ('rotate', 'longest')},
            **{mode: scg(masks, t2p, mode)[0] for mode in SCANS}}


def prospective():
    for r in read('references/community/gr-ids.json'):
        if r['arch'] != 'AD103':
            continue
        check(r['widths'] == [6, 6, 6, 4, 6, 6, 6] and len(r['status']) == 7
              and r['stat_gpc'] & 127 == 0, 'unexpected AD103 layout')
        active = [((1 << w) - 1) & ~v for v, w in zip(r['status'], r['widths'])]
        masks = sorted(active, key=int.bit_count)
        check([m.bit_count() for m in masks] == r['printed_tpc_counts'], 'GR counts')
        yield r['source'], masks


# Four entries are the smallest possible probe for six distinct partitions.
# There are only five equality patterns on three positions.
PROBE = (6, 26, 27, 33)
POLICIES = ('rotate', 'longest', 'virtual', 'last')


def partition(labels):
    """Canonical equality pattern. The label values do not identify physical GPCs."""
    lookup = {}
    return tuple(lookup.setdefault(x, len(lookup)) for x in labels)


def forecasts():
    rows = {}
    for source, masks in prospective():
        tag = source.split('-')[-1]
        cases = models(masks)
        # The two increasing-scan variants give the same GPC order here.
        check([g for g, k in cases['first']] == [g for g, k in cases['virtual']],
              'SCG outer orders differ')
        for mode in POLICIES:
            key = (tag, mode)
            check(key not in rows, 'duplicate report')
            rows[key] = tuple(g for g, k in cases[mode])
    check(len(rows) == 8 and all(len(v) == 38 for v in rows.values()), 'AD103 coverage')
    return rows


def identify(labels, rows):
    """Use all pairwise equalities, for either four selected or 38 complete labels."""
    check(len(labels) in (4, 38) and all(type(v) is int and v >= 0 for v in labels),
          'supply four probe labels or 38 complete group labels')
    indices = PROBE if len(labels) == 4 else range(38)
    return [key for key, seq in rows.items()
            if partition(seq[i] for i in indices) == partition(labels)]


def survey(rows):
    """Count four-index probes with six distinct outcomes, then include two controls."""
    tests = [v for (tag, mode), v in rows.items() if mode != 'last']
    controls = [v for (tag, mode), v in rows.items() if mode == 'last']
    # Encode row equality as a bit mask over hypotheses. A probe distinguishes
    # two rows iff at least one of its six comparisons has unequal bits for them.
    patterns = {(i, j): sum((v[i] == v[j]) << n for n, v in enumerate(tests + controls))
                for i, j in combinations(range(38), 2)}

    def separates(blocks, n):
        classes = [(1 << n) - 1]
        for pattern in blocks:
            # Each new comparison splits the current classes into two.
            classes = [part for x in classes for part in (x & pattern, x & ~pattern) if part]
        return all(x.bit_count() == 1 for x in classes)

    core, extended = [], []
    for qs in combinations(range(38), 4):
        blocks = [patterns[p] for p in combinations(qs, 2)]
        if separates(blocks, len(tests)):
            core.append(qs)
            if separates(blocks, len(rows)):
                extended.append(qs)
    return core, extended


def anomalies(order):
    """A strict ascending local scan must save the largest local rank for last."""
    ends = {}
    for g, k in order:
        ends[g] = k
    counts = Counter(g for g, k in order)
    return {g: k for g, k in ends.items() if k != counts[g] - 1}


def replay():
    result = {}
    for name, masks, t2p, pairs in examples():
        check(sorted(pairs) == [[g, k] for g, m in enumerate(masks) for k in range(m.bit_count())],
              'bad pair coverage')
        details = {}
        for mode in SCANS:
            predicted, ties = scg(masks, t2p, mode)
            details[mode] = dict(pair_errors=positions(predicted, pairs),
                                 group_errors=sum(g != h for (g, k), (h, j) in zip(predicted, pairs)),
                                 tied_steps=sum(n > 1 for n in ties))
        result[name] = dict(total=len(pairs), ends=anomalies(pairs), scores=details)
    return result


def virtual_drops():
    """Direct counterexamples to any global sort primarily by increasing virtual ID."""
    out = {}
    for report in read(EVIDENCE):
        v = report['virtual']
        if v is not None:
            out[report['arch']] = [(q, v[q-1], v[q]) for q in range(1, len(v)) if v[q-1] > v[q]]
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check', action='store_true', help='verify observations and probe search')
    p.add_argument('--labels', nargs='+', type=int,
                   help='group labels in q order at 6 26 27 33, or all q from 0 through 37')
    args = p.parse_args()
    rows = forecasts()
    if args.labels is not None:
        if len(args.labels) not in (4, 38) or min(args.labels) < 0:
            p.error('supply 4 or 38 nonnegative labels')
        matches = identify(args.labels, rows)
        print('Compatible AD103 outer-order classes:', matches or 'none')
        if not args.check:
            return
    result = replay()
    drops = virtual_drops()
    print('Recorded virtual-ID drops (q, previous, current):', drops)
    for name, r in result.items():
        print(name, r['total'], 'pairs. Error counts:',
              {k: len(v['pair_errors']) for k, v in r['scores'].items()}, 'ends:', r['ends'])
    print('Conditional AD103 group signatures at q', PROBE)
    for (tag, mode), seq in rows.items():
        print(tag, mode, partition(seq[q] for q in PROBE))
    if args.check:
        check(drops == dict(AD104=[(11, 2, 0)], GA104=[(9, 1, 0)],
                            TU116=[(5, 1, 0)], GA106=[]), 'changed virtual-ID sequence')
        check([r['total'] for r in result.values()] == [23, 19, 11, 41, 64, 14, 33], 'examples')
        for name, r in result.items():
            first, last, virtual = (r['scores'][key] for key in SCANS)
            check(first['group_errors'] == 0 and not virtual['pair_errors'], name)
            check(first['pair_errors'] == (list(range(5, 14)) if name == 'GA106' else []), name)
            check(len(last['pair_errors']) == r['total'], name)
            check(r['ends'] == ({0: 1, 1: 3, 2: 3} if name == 'GA106' else {}), name)
        core, extended = survey(rows)
        check(len(core) == 14 and len(extended) == 5 and PROBE in extended, 'probe search')
        print('Four-index probes for six and eight distinct signatures:', len(core), len(extended))


if __name__ == '__main__':
    main()
