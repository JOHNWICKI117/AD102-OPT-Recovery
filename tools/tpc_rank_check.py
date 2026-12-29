"""Check two precomputed order predictions against saved 575 tables, then run local controls."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
from math import factorial, prod
from pathlib import Path
from struct import unpack_from

if __package__:
    from .gr_order import check, read, ROOT
    from .grfs_extract import BASE, SOURCES, extract
    from .tpc_rank import enabled, predict
else:
    from gr_order import check, read, ROOT
    from grfs_extract import BASE, SOURCES, extract
    from tpc_rank import enabled, predict

PREDICTIONS = 'experiments/rank-predictions.json'
TEXT = 'references/community/grfs-order.json'
BOOTS = 'references/community/boot-order.json'
PINS = {
    'GA102': ('ga102_boot1.bin', 1152928, '82ea43fd1629a4cee92e14a223aa0fabfbe744fdeb9b006ffb42e69da4cba7d0',
              (165608,537192), (195224,566808)),
    'AD102': ('ad102_boot1.bin', 1140256, '85f0544b89b05ad2f285fd0dc996a786758d51641f847500dcaab2e3f94ac0b6',
              (157312,519144), (186928,548760)),
}


def pair_table(block):
    """The pinned 575 internal SM table has 240 seven-u16 rows per engine."""
    check(len(block) == 8*3364, 'SM table size')
    ns, nt = unpack_from('<HH',block,3360)
    check(0 < ns == 2*nt <= 240 and
          all(unpack_from('<HH',block,3364*i+3360) == (0,0) for i in range(1,8)), 'SM totals')
    out = []
    for i in range(ns):
        g,k,sm_id,q,virtual,_,_ = unpack_from('<7H',block,14*i)
        check((sm_id,q) == (i%2,i//2) and virtual == 0, 'unexpected SM identifiers')
        if sm_id:
            check(out[-1] == [g,k], 'split SM pair')
        else:
            out.append([g,k])
    check(len({tuple(p) for p in out}) == nt, 'pair reused')
    return out


def boot(raw, arch):
    """Use only the two repeated mask and SM tables at known file offsets."""
    name, size, digest, m, s = PINS[arch]
    check(len(raw) == size and sha256(raw).hexdigest() == digest, 'incorrect source file')
    def copies(positions, length):
        a,b = (raw[i:i+length] for i in positions)
        check(len(a) == length and a == b, 'different or incomplete repeats')
        return a
    masks = copies(m, 8*296)
    slots = unpack_from('<I',masks)[0]
    physical = unpack_from('<12I',masks,4)
    counts = unpack_from('<12I',masks,52)
    check(unpack_from('<I',masks,100)[0] == slots and
          enabled(slots) == [p for p,v in enumerate(physical) if v], 'mask coverage')
    n = slots.bit_count()
    check(not any(counts[n:]), 'unexpected additional counts')
    return dict(arch=arch, source=BASE+name, sha256=digest, gpc_mask=slots,
                physical_tpc=[[p,physical[p]] for p in enabled(slots)], logical_counts=list(counts[:n]),
                pair_coordinates=pair_table(copies(s,8*3364)))


def errors(predicted, observed):
    check(len(predicted) == len(observed), 'unequal coverage')
    return sum(a != b for a,b in zip(predicted,observed))


def order_scores(masks, pairs):
    check(len(masks) <= 12 and all(0 < m < 64 and type(m) is int for m in masks), 'unexpected masks')
    counts = [m.bit_count() for m in masks]
    expected = predict(masks)
    check(all(type(v) is int for row in pairs for v in row) and
          sorted(pairs) == sorted(expected), 'pair coordinates do not cover the groups')
    # Two controls. One follows the bit numbers monotonically. The other discards gaps.
    direct = [[g,k] for p,g,k in sorted((p,g,k) for g,m in enumerate(masks)
                                        for k,p in enumerate(enabled(m)))]
    compact = predict([(1<<n)-1 for n in counts])
    return dict(pairs=len(pairs), mismatches=errors(expected,pairs),
                increasing_bit_errors=errors(direct,pairs), compact_first_errors=errors(compact,pairs),
                count_only_gpc_maps=prod(factorial(n) for n in Counter(counts).values()))


def external(sample, frozen=None):
    arch = sample['arch']
    physical = sample['physical_tpc']
    check([p for p,m in physical] == enabled(sample['gpc_mask']), 'GPC positions')
    counts = sample['logical_counts']
    if frozen is None:
        path = SOURCES[arch][0]
        check(sample['source'] == BASE+path, 'wrong GRFS source')
        check(sample['optional_mask'] == (None if sample['optional_mask_status'] else sample['gpc_mask']),
              'failed mask returned as an observation')
        ids = sample['chiplets']
        check(sorted(ids) == enabled(sample['gpc_mask']) and
              [dict(physical)[p] for p in ids] == sample['tpc_masks'], 'CHIPLET and TPC masks disagree')
        masks = sample['tpc_masks']
    else:
        name,_,digest,*_ = PINS[arch]
        check(sample['source'] == BASE+name and sample['sha256'] == digest and
              frozen['file'] == name and frozen['arch'] == arch, 'wrong prediction source')
        masks = frozen['active']
        # A repeated mask is not an independent measurement of chiplet ordering.
        check(sorted(masks) == sorted(m for p,m in physical), 'unexpected active masks')
        check(frozen['order'] == predict(masks), 'prediction no longer reproduced')
    check(counts == [m.bit_count() for m in masks], 'logical counts disagree')
    return order_scores(masks,sample['pair_coordinates'])


def observation():
    """Project the local sorted CUPTI bit positions to ranks within each observed affinity group."""
    rows = read('experiments/affinity-bound.json')['summary']['rows']
    check([r['logical_tpc'] for r in rows] == list(range(33)), 'CUPTI label coverage')
    groups, pairs = Counter(), {}
    for r in rows:
        a,b = r['sm_ids']
        check(a%2 == 0 and b == a+1 and a//2 not in pairs, 'local pair')
        g = r['affinity']
        pairs[a//2] = [g,groups[g]]
        groups[g] += 1
    check(sorted(pairs) == list(range(33)) and sorted(groups.items()) ==
          list(enumerate([5,5,5,6,6,6])), 'local profile')
    return [pairs[q] for q in range(33)]


def search(pairs):
    """Exhaust the three missing-bit choices. No stored physical layout is used in this step."""
    matches, group_only, histogram = [], [], Counter()
    for missing in product(range(6),repeat=3):
        predicted = predict([63 ^ (1<<p) for p in missing] + [63]*3)
        n = errors(predicted,pairs)
        histogram[n] += 1
        if not n:
            matches.append(list(missing))
        if [g for g,k in predicted] == [g for g,k in pairs]:
            group_only.append(list(missing))
    return dict(tested=sum(histogram.values()), exact=matches, groups_alone=group_only,
                next_best_errors=min((n for n in histogram if n), default=None))


def local():
    pairs = observation()
    outcome = search(pairs)
    masks = [62,62,62,63,63,63]
    comparison = order_scores(masks,pairs)
    # Neither archive was captured with the CUDA work. Count possible label assignments separately.
    options = {}
    for name in ('local-history','screenshot'):
        block = read(f'experiments/{name}.json')['blocks'][0]
        active = [r for r in block['rows'] if not r['whole_disabled']]
        observed = [sum(1<<i for i,v in enumerate(r['cells']) if v=='ON') for r in active]
        check(sorted(observed) == masks and not block['issues'], 'unexpected archival mask multiset')
        options[name] = [r['gpc'] for r,m in zip(active,observed) if m == 62]
    return dict(search=outcome,scores=comparison,possible_short_slots=options)


def replay():
    for path,digest in [('tools/tpc_rank.py','3a258c059a2f015a42d1875fc8277aeb83b5e99178ab93e3877d596f3dfa8165'),
                        (PREDICTIONS,'c3ba92b8a20c676e40e4cd5f24ff8af1f1da1d88b170b09779fa9a2dd1eafa89')]:
        check(sha256((ROOT/path).read_bytes().replace(b'\r\n',b'\n')).hexdigest() == digest, 'frozen input changed')
    training, validation, fixed = read(TEXT), read(BOOTS), read(PREDICTIONS)
    check([s['arch'] for s in training] == list(SOURCES) and
          [s['arch'] for s in validation] == [s['arch'] for s in fixed['cases']] == list(PINS) and
          fixed['revision'] in BASE, 'unexpected record set')
    reports = {s['arch']:external(s) for s in training}
    reports.update({s['arch']:external(s,c) for s,c in zip(validation,fixed['cases'])})
    return reports, local()


def verify(directory):
    for data in read(TEXT)+read(BOOTS):
        arch = data['arch']
        with (directory/data['source'].split('/')[-1]).open('rb') as file:
            raw = file.read(1_200_000)
        measured = extract(raw,arch) if arch in SOURCES else boot(raw,arch)
        check(measured == data, 'source extraction differs for '+arch)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--verify-files',type=Path)
    args = parser.parse_args()
    if args.verify_files:
        verify(args.verify_files)
    reports, result = replay()
    for arch, scores in reports.items():
        print(arch, scores)
    print('AD102 local proxy', result)
    check([v['pairs'] for v in reports.values()] == [23,19,11,41,64] and
          all(v['mismatches']==0 for v in reports.values()), 'external result changed')
    check(result['search']['exact'] == [[0,0,0]], 'local result changed')


if __name__ == '__main__':
    main()
