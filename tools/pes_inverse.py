"""Invert the order within a GPC under a conditional SCG tie rule. Pure Python."""
import argparse
from collections import Counter
from itertools import combinations, product
import json

if __package__:
    from .gr_order import check, read
    from .pes_trace import TEXT, BOOTS, EVIDENCE
    from .scg_order import score
    from .bit_orders import samples, solutions, constraints, profiles, NAMES
    from .tpc_rank_check import observation
else:
    from gr_order import check, read
    from pes_trace import TEXT, BOOTS, EVIDENCE
    from scg_order import score
    from bit_orders import samples, solutions, constraints, profiles, NAMES
    from tpc_rank_check import observation


def permutation(xs, n):
    check(1 <= n <= 9 and len(xs) == n and all(type(i) is int for i in xs)
          and sorted(xs) == list(range(n)), 'expected a dense permutation')


def segments(sizes):
    start = 0
    for size in sizes:
        check(type(size) is int and size > 0, 'empty or invalid PES')
        yield range(start, start + size)
        start += size


def encodable(sizes, u):
    """u[k] is the proposed dense internal ID. k packs the PESs in order."""
    permutation(u, sum(sizes))
    return all(all(u[k] < u[k+1] for k in section[:-1]) for section in segments(sizes))


def member_masks(sizes, u):
    check(encodable(sizes, u), 'internal IDs must increase within each PES')
    return tuple(sum(1 << u[k] for k in section) for section in segments(sizes))


def nonpes(masks):
    """Forward conversion. Return local k indexed by internal u."""
    check(masks and all(type(m) is int and 0 < m < 512 for m in masks), 'PES mask')
    n = sum(m.bit_count() for m in masks)
    check(n <= 9 and all(a & b == 0 for a, b in combinations(masks, 2))
          and sum(masks) == (1 << n)-1, 'overlap, hole or out-of-range ID')
    out = []
    for u in range(n):
        preceding = 0
        for m in masks:
            if m & (1 << u):
                out.append(preceding + (m & ((1 << u)-1)).bit_count())
                break
            preceding += m.bit_count()
    return tuple(out)


def inverse(order, p, last=False):
    """Return (ordered PES sizes, all possible u by k), or (None, ()) on contradiction.

    The last p local visits remove the final member of each PES. First-max
    keeps the greatest internal ID of each PES to the end. Reflect k and u
    and reverse PES order to implement last-max with the same construction.
    """
    n = len(order)
    permutation(order, n)
    check(type(p) is int and 1 <= p <= n, 'PES count outside 1..n')
    seq = tuple(n-1-k if last else k for k in order)
    ends = sorted(seq[-p:])
    if ends[-1] != n-1:
        return None, ()
    sizes = tuple(b-a for a, b in zip([-1]+ends, ends))
    candidates = []
    # Both parts must be increasing in u. Choose which u values go to the
    # second part, then check the ascending order inside each PES.
    for tail in combinations(range(n), p):
        head = tuple(i for i in range(n) if i not in tail)
        label = dict(zip(seq, head + tail))
        u = tuple(label[k] for k in range(n))
        if encodable(sizes, u):
            candidates.append(tuple(n-1-i for i in reversed(u)) if last else u)
    if not candidates:
        return None, ()
    return (sizes[::-1] if last else sizes), tuple(sorted(candidates))


def forward(groups, last=False):
    """Score all remaining (g,u) candidates, then convert the selected u to k."""
    ids = [nonpes(ms) for ms in groups]
    caps = list(map(len, ids))
    left = list(caps)
    active = {(g, u): (g, j) for g, ms in enumerate(groups) for j, m in enumerate(ms)
              for u in range(caps[g]) if m & (1 << u)}
    sizes = Counter(active.values())
    p = len(sizes)
    check(0 < p <= 512, 'require strict PES score separation')
    rows = []
    while active:
        def key(item):
            g, u = item
            remain = left.copy()
            remain[g] -= 1
            rating = score(caps, remain, len(sizes) - (sizes[active[item]] == 1), p)
            return rating, (g, u) if last else (-g, -u)
        g, u = max(active, key=key)
        rows.append((g, ids[g][u]))
        left[g] -= 1
        pes = active.pop((g, u))
        sizes[pes] -= 1
        if not sizes[pes]:
            del sizes[pes]
    return tuple(rows)


def archives():
    """Read the logical PES count and local visits without using physical TPC masks."""
    extra = read(EVIDENCE)
    counts = read('references/community/pes-index.json')
    records = read(TEXT) + read(BOOTS) + [extra[-1]]
    check(len(counts) == len(records) == len(extra) == 6, 'archive coverage')
    for r, num, more in zip(records, counts, extra):
        name = r['arch']
        check(name == num['arch'] == more['arch'], 'record mismatch')
        pairs = tuple(map(tuple, r['pair_coordinates']))
        ps = tuple(x for x in num['num'] if x)
        check(list(ps) == num['num'][:len(ps)] and set(g for g, _ in pairs) == set(range(len(ps))),
              'logical counts')
        rows = []
        for g, p in enumerate(ps):
            indices = [q for q, (group, _) in enumerate(pairs) if group == g]
            order = tuple(pairs[q][1] for q in indices)
            sizes, choices = inverse(order, p)
            check(choices, 'first-maximum rule contradicted')
            v = more['virtual']
            if v is not None:
                check(len(v) == len(pairs), 'incomplete virtual list')
                v = tuple(v[q] for q in sorted(indices, key=lambda q: pairs[q][1]))
                permutation(v, len(order))
                check(v in choices, 'reported v is not an admissible internal order')
            rows.append((order, p, sizes, choices, v))
        yield name, pairs, rows


def common_maps(equations):
    """Shared six-bit position-to-PES labels, padding narrower records with zeros."""
    out = []
    for mapping in product(range(3), repeat=6):
        for mask, sizes in equations.items():
            hist = Counter(mapping[b] for b in range(6) if mask & (1 << b))
            if tuple(hist[j] for j in range(3)) != sizes + (0,)*(3-len(sizes)):
                break
        else:
            out.append(mapping)
    return out


def missing_bits(maps, target):
    """One six-position map shared across three short groups on the same die."""
    triples = set()
    for mapping in maps:
        gaps = []
        for i in range(6):
            left = mapping[:i] + mapping[i+1:]
            if tuple(left.count(j) for j in range(3)) == target:
                gaps.append(i)
        triples.update(product(gaps, repeat=3))
    return triples


def local_proxy(boards, all_fits):
    """Use observed affinity and within-label CUPTI ranks as conditional proxies only."""
    pairs = observation()
    check(len(pairs) == 33 and {g for g, _ in pairs} == set(range(6)), 'local coverage')
    found = []
    for g in range(6):
        ks = tuple(k for group, k in pairs if group == g)
        options = [inverse(ks, p)[0] for p in range(1, 4)]
        check(options[:2] == [None, None] and options[2], 'ambiguous local PES count')
        found.append(options[2])
    check(found == [(1, 2, 2)]*3 + [(2, 2, 2)]*3, 'local size pattern')

    full_only = common_maps({63: found[-1]})
    external, = (rows for name, _, rows in boards if name == 'AD102')
    _, active, _, position_map, _ = next(r for r in samples() if r[0] == 'AD102')
    ad102_fits = common_maps({mask: r[2] for mask, r in zip(active, external)})
    levels = (full_only, ad102_fits, all_fits, [position_map])
    sets = [missing_bits(group, found[0]) for group in levels]
    check(all(set(y) < set(x) for x, y in zip(levels, levels[1:])), 'non-nested maps')
    check(all(y < x for x, y in zip(sets, sets[1:])), 'non-nested gap sets')
    totals = [(len(group), len(gaps)) for group, gaps in zip(levels, sets)]
    check(totals == [(90, 96), (30, 36), (2, 15), (1, 8)], 'mask ambiguity')
    return totals


def profile_test():
    """Apply the extra first-max and ordered-PES assumptions to an unscored profile."""
    candidates = list(solutions(constraints(samples())))
    variants = profiles(candidates)['8156510705']
    # With the observed AD102 position map both short masks give (2,1,2).
    pes = next(r[3] for r in samples() if r[0] == 'AD102')
    for mask in (55, 59):
        members = [pes[i] for i in range(6) if mask & (1 << i)]
        check([members.count(j) for j in range(3)] == [2, 1, 2], 'short PES occupancy')
    possible = []
    for name, grids in zip(NAMES, variants):
        if any(all(inverse(ks[q::11][:5], 3)[0] == (2, 1, 2) for q in (9, 10)) for ks in grids):
            possible.append(name)
    check(possible == ['longest'], 'conditional 4090 comparison')
    return possible


def crosscheck(boards):
    """Only now compare the inferred sizes to the separately archived active masks."""
    records = list(samples())
    equations = {}
    for (name, pairs, rows), (arch, masks, actual, pes, _) in zip(boards, records):
        check((arch, actual, len(masks)) == (name, pairs, len(rows)), 'mask join')
        for mask, (_, p, sizes, _, _) in zip(masks, rows):
            check(equations.setdefault(mask, sizes) == sizes, 'inconsistent mask equation')
            labels = [pes[i] for i in range(len(pes)) if mask >> i & 1]
            check(sizes == tuple(labels.count(j) for j in range(p)), 'PES cross-check')
    fits = common_maps(equations)
    check(fits == [(0, 0, 1, 1, 2, 2), (0, 1, 1, 0, 2, 2)], 'unexpected placement solutions')
    # Check the input symmetry against the independent fixed-order comparison.
    models = list(solutions(constraints(records)))
    exchange = (0, 3, 2, 1, 4, 5)
    check(all((mask >> 1 & 1) == (mask >> 3 & 1) for mask in equations), 'bit signatures')
    check(tuple(tuple(exchange[b] for b in seq) for seq in models[0]) == models[1],
          'static model renaming')
    return fits


def evaluate():
    boards = list(archives())
    total = virtual = last = unique = 0
    counts = Counter()
    for _, pairs, rows in boards:
        groups = []
        for order, p, sizes, choices, v in rows:
            total += 1
            virtual += v is not None
            last += bool(inverse(order, p, last=True)[1])
            unique += len(choices) == 1
            counts[order, sizes, len(choices)] += 1
            # An arbitrary witness if v was absent, never an observation.
            groups.append(member_masks(sizes, v if v is not None else choices[0]))
        check(forward(groups) == pairs, 'cross-group interleaving mismatch')
    check((total, virtual, last, unique) == (33, 15, 6, 0), 'archive result')
    check(sum(len(pairs) for _, pairs, _ in boards) == 172, 'archive length')
    maps = crosscheck(boards)
    return dict(groups=total, with_v=virtual, allow_last=last, unique_u=unique, maps=maps,
                local_map_and_gap_counts=local_proxy(boards, maps),
                profile_under_extra_assumptions=profile_test(),
                physical_gpc_numbers=None, confirmed_recovery=False,
                rows=[dict(k=seq, sizes=sizes, possible_u=m, groups=n)
                      for (seq, sizes, m), n in sorted(counts.items())])


def query(order, pes, v=None, last=False):
    sizes, choices = inverse(order, pes, last=last)
    if v is not None:
        permutation(v, len(order))
        choices = tuple(u for u in choices if u == tuple(v))
    return dict(compatible=bool(choices), sizes=sizes if choices else None,
                solutions=[dict(u_by_k=u, pes_masks=member_masks(sizes, u)) for u in choices])


def digits(value):
    if not (value.isascii() and value.isdigit() and len(value) <= 9):
        raise argparse.ArgumentTypeError('use one digit per local entry')
    return tuple(map(int, value))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--order', type=digits, help='local k in increasing global q within one GPC')
    parser.add_argument('--pes', type=int, help='number of active PESs in that GPC')
    parser.add_argument('--virtual', type=digits, help='optional v in increasing k, testing u = v')
    parser.add_argument('--last', action='store_true', help='use last maximum for the local test')
    args = parser.parse_args()
    if (args.order is None) != (args.pes is None) or (args.order is None and (args.virtual or args.last)):
        parser.error('--order and --pes must be supplied together for a local test')
    try:
        report = evaluate() if args.order is None else query(args.order, args.pes, args.virtual, args.last)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, separators=(',', ':')))
