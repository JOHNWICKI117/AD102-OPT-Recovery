"""Offline comparison of group sequences with a two-stage ordering hypothesis.

gb10b() models only the public three-GPC example. The generic inverse
deliberately relaxes its dimensions and supported profiles. No hardware I/O.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import subprocess

if __package__:
    from .bit_orders import samples
    from .gr_order import check, read
    from .hopper_order import canonical, OBSERVED
    from .tpc_rank_check import observation
else:
    from bit_orders import samples
    from gr_order import check, read
    from hopper_order import canonical, OBSERVED
    from tpc_rank_check import observation


PCIE = '0123456'*7 + '123456' + '06'


def pcie(page):
    """Appendix A, Figure 17. Six rows of 8 + 8 IDs, then two rows of 9."""
    caption = 'Figure 17. Physical SM layout on an H100 PCIe.'
    check(page.count(caption) == 1, 'figure caption')
    rows = []
    for line in page.split(caption)[0].splitlines():
        row = re.search(r'(?<!\S)(\d+(?:[ \t]+\d+){8,})\s*$', line)
        if row:
            rows.append(list(map(int, row[1].split())))
    check(list(map(len, rows)) == [16]*6 + [9]*2, 'figure rows')
    labels = [None]*114
    for i, row in enumerate(rows):
        for j, sm in enumerate(row):
            check(0 <= sm < 114 and labels[sm] is None, 'duplicate or invalid ID')
            check(sm % 2 == i % 2 and (i % 2 == 0 or sm == rows[i-1][j]+1), 'SM pair')
            labels[sm] = i//2*2 + (j >= 8 and i < 6)
    check(None not in labels and labels[::2] == labels[1::2], 'incomplete pairs')
    return canonical(labels[::2])


def verify_pcie(path):
    paper = read(OBSERVED)['H200']
    with path.open('rb') as source:
        pdf = source.read(paper['bytes']+1)
    check(len(pdf) == paper['bytes'] and sha256(pdf).hexdigest() == paper['sha256'],
          'PDF differs from pinned source')
    cmd = ['pdftotext', '-f', '13', '-l', '13', '-layout', '-enc', 'UTF-8', '-', '-']
    page = subprocess.run(cmd, input=pdf, capture_output=True, check=True, timeout=30)
    check(pcie(page.stdout.decode('utf-8')) == PCIE, 'PCIe membership changed')


def rounds(priority, counts):
    """Visit every nonempty group once per level."""
    return tuple(g for j in range(max(counts.values(), default=0)) for g in priority if j < counts[g])


def gb10b(counts, mig_support=False):
    """Ordinary SM table projected to one entry per TPC, for three logical groups only."""
    counts = tuple(counts)
    check(len(counts) == 3 and all(type(n) is int and 1 <= n <= 4 for n in counts),
          'requires three positive counts up to four')
    order = sorted(range(3), key=counts.__getitem__)
    # Profile lookup uses the original order. The skyline itself uses the sorted order.
    bit = None if mig_support else {(3, 3, 4): 2, (2, 4, 4): 6}.get(counts)
    heights = [2, 3, 4] if bit is not None else [counts[g] for g in order]
    main = dict(zip(order, heights))
    rest = {g: counts[g]-main[g] for g in order}
    check(min(rest.values()) >= 0 and sum(rest.values()) == int(bit is not None), 'profile')
    rows = []
    seen = Counter()
    for q, g in enumerate(rounds(order, main) + rounds(order, rest)):
        vgpc = order.index(g) if q < sum(heights) else 3 + bit
        rows.append((g, seen[g], vgpc))
        seen[g] += 1
    return dict(heights=heights, sorted_groups=order, singleton_mask=0 if bit is None else 1 << bit,
                fields=['logical_group', 'internal_tpc', 'virtual_group'], rows=rows)


def layout(seq, cut, priority='sorted', grouped=False):
    """Check one proposed cut. Every suffix member gets a separate singleton slot.

    sorted: share priority, ascending final counts and ascending main heights.
    shared: keep shared priority and ascending heights, drop sorted final counts.
    free: independent priorities, neither size ordering imposed.
    """
    check(priority in ('sorted', 'shared', 'free') and 0 <= cut <= len(seq), 'invalid trial')
    a, b = tuple(seq[:cut]), tuple(seq[cut:])
    h, z = Counter(a), Counter(b)
    # Zero-height groups come first in the generalized ascending skyline.
    # They only occur in the suffix, so its first appearances order them.
    order = tuple(g for g in z if g not in h) + tuple(h)
    sizes = [h[g]+z[g] for g in order]
    heights = [h[g] for g in order]
    if priority == 'sorted' and sizes != sorted(sizes):
        return None
    if priority != 'free' and heights != sorted(heights):
        return None
    if rounds(order, h) != a:
        return None
    tail_order = tuple(z) if priority == 'free' else order
    tail = tuple(g for g in tail_order for _ in range(z[g])) if grouped else rounds(tail_order, z)
    if tail != b:
        return None
    return dict(cut=cut, priority=order, counts=sizes, heights=heights,
                residual=[z[g] for g in order], singleton_slots=len(b))


def cuts(seq, priority='sorted', grouped=False):
    return [b for b in range(len(seq)+1) if layout(seq, b, priority, grouped) is not None]


def compare(seq):
    return {policy: dict(rounds=cuts(seq, policy), grouped=cuts(seq, policy, True))
            for policy in ('sorted', 'shared', 'free')}


def restarted_tail(priority, remaining, assigned):
    """Separate sensitivity check for a partially assigned suffix, with a restarted sweep.

    The second part would not have valid singleton labels. This never
    counts as a complete fit in layout().
    """
    check(set(priority) == set(remaining) and len(priority) == len(remaining) and
          all(type(x) is int and x >= 0 for x in remaining.values()) and
          0 < assigned <= sum(remaining.values()), 'invalid residual test')
    part = rounds(priority, remaining)[:assigned]
    left = Counter(remaining)
    left.subtract(part)
    return part + rounds(priority, left)


def sensitivity(prefix, counts):
    """Hold the first 62 labels and a multiset of final group sizes fixed."""
    check(len(prefix) == 62 and set(prefix) == set('01234567'), 'Hopper prefix')
    totals = Counter()
    sorted_fits = []
    for suffix in product('01234567', repeat=4):
        seq = prefix + ''.join(suffix)
        if sorted(Counter(seq).values()) != counts:
            continue
        totals['completions'] += 1
        for policy in ('sorted', 'shared', 'free'):
            fits = [layout(seq, 62, policy, grouped) is not None for grouped in (False, True)]
            for key, hit in zip(('rounds', 'grouped', 'both'), (*fits, all(fits))):
                totals[f'{policy}_{key}'] += int(hit)
            if fits[0] and policy == 'sorted':
                sorted_fits.append(seq[62:])
    return dict(totals=totals, sorted_round_tails=sorted_fits)


def earlier():
    """Canonical sequences from previously published coordinates plus a separate local proxy."""
    for name, _, pairs, _, v in samples():
        seen = Counter()
        differences = []
        for q, (g, _) in enumerate(pairs):
            if v is not None and v[q] != seen[g]:
                differences.append(q)
            seen[g] += 1
        yield name, canonical([g for g, _ in pairs]), differences if v is not None else None
    yield 'local-proxy', canonical([g for g, _ in observation()]), None


def controls():
    out = {}
    for name, seq, errors in earlier():
        fits = cuts(seq)
        check(len(fits) == 1, 'expected one cut under generalized priority')
        b, = fits
        witness = layout(seq, b)
        check(0 in witness['heights'] and max(witness['heights']) == 1, 'control heights')
        out[name] = dict(cut=b, residual=len(seq)-b, virtual_errors=errors)
    check([r['residual'] for r in out.values()] == [20, 15, 9, 35, 55, 12, 30],
          'earlier profiles')
    check([r['virtual_errors'] for r in out.values()] ==
          [[3, 7, 11], [4, 9], [2, 5], None, None, [], None], 'ordinal comparison')
    return out


def replay():
    cases = read(OBSERVED)
    results = {}
    for name in ('H100', 'H200'):
        seq = cases[name]['membership']
        check(len(seq) == 66 and seq == canonical(seq), 'pair projection')
        report = compare(seq)
        scan = sensitivity(seq[:62], sorted(Counter(seq).values()))
        check(scan['sorted_round_tails'] == (['0000'] if name == 'H100' else ['0450']),
              'tail alternatives')
        results[name] = dict(cuts=report, sensitivity=scan)
    check(cases['H100']['membership'][:62] == cases['H200']['membership'][:62], 'prefix')
    check(results['H100']['cuts']['sorted']['rounds'] == [62] and
          results['H200']['cuts']['free']['rounds'] == [] and
          results['H200']['cuts']['shared']['grouped'] == [62], 'model results')
    results['H100-PCIe'] = dict(cuts=compare(PCIE))
    check(results['H100-PCIe']['cuts']['sorted']['rounds'] == [55], 'PCIe cuts')
    return dict(hopper=results, controls=controls(), confirmed_recovery=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--verify-pcie', type=Path, help='verify Figure 17 from the pinned local PDF')
    mode.add_argument('--counts', type=int, nargs=3, help='three GB10B counts in logical group order')
    mode.add_argument('--membership', help='generalized model, one hexadecimal group label per pair')
    parser.add_argument('--mig-support', action='store_true', help='use with --counts')
    args = parser.parse_args()
    if args.mig_support and args.counts is None:
        parser.error('--mig-support requires --counts')
    if args.membership is not None:
        seq = args.membership.lower()
        if not 1 <= len(seq) <= 240 or set(seq) - set('0123456789abcdef'):
            parser.error('expected 1..240 hexadecimal group labels')
        result = compare(seq)
    elif args.counts is not None:
        try:
            result = gb10b(args.counts, args.mig_support)
        except ValueError as exc:
            parser.error(str(exc))
    else:
        if args.verify_pcie:
            verify_pcie(args.verify_pcie)
        result = replay()
    print(json.dumps(result, separators=(',', ':')))
