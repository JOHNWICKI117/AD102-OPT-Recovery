"""Score two fixed GA106 hypotheses and contrast two post-hoc grouping models."""
import argparse
from hashlib import sha256
from itertools import permutations, product
from pathlib import Path

if __package__:
    from .gr_order import ROOT, check, read
    from .tpc_rank import enabled, predict
    from .tpc_rank_check import TEXT, BOOTS, PREDICTIONS, observation, errors
    from .pes_trace import GA106, EVIDENCE, BASE, verify
else:
    from gr_order import ROOT, check, read
    from tpc_rank import enabled, predict
    from tpc_rank_check import TEXT, BOOTS, PREDICTIONS, observation, errors
    from pes_trace import GA106, EVIDENCE, BASE, verify

PIN = '02583f4ac91704560f3630ed57225aa7c291430af3e55848389f02fe25cfab03'


def positions(expected, observed):
    check(len(expected) == len(observed), 'coverage')
    return [i for i,(x,y) in enumerate(zip(expected,observed)) if x != y]


def compatible_slots(by_slot, counts):
    """All physical assignments consistent with the GA106 logical counts."""
    check(len(by_slot) == len(counts) == 3, 'GA106 only')
    return [list(p) for p in permutations(range(3))
            if [len(enabled(by_slot[i])) for i in p] == counts]


def check_pairs(masks, pairs):
    check(all(len(row)==2 and all(type(x) is int for x in row) for row in pairs)
          and sorted(pairs) == sorted(predict(masks)), 'incomplete pair coordinates')


def common_planes(masks, pairs, width):
    """Necessary condition for any common visitation of the bit positions, ignoring ties."""
    check(1 <= width <= 6 and max(masks) < 1<<width, 'width')
    check_pairs(masks,pairs)
    active = [enabled(m) for m in masks]
    observed = [[k for group,k in pairs if group == g] for g in range(len(masks))]
    return [order for order in permutations(range(width))
            if all([bits.index(p) for p in order if p in bits] == local
                   for bits,local in zip(active,observed))]


def frozen(f, sample):
    check(sample['source'] == BASE+f['file'] and f['width'] == 5 and f['gpc_mask'] == 7,
          'wrong target')
    counts = f['logical_counts']
    maps = compatible_slots(f['by_slot'],counts)
    check(maps and maps == f['logical_to_slot'], 'missing assignment')
    candidates = [[f['by_slot'][s] for s in order] for order in maps]
    masks = f['measured']['active']
    check(all(m == masks for m in candidates), 'different mask lists must be scored separately')
    check(f['counts_only']['active'] == [((1<<n)-1) << (5-n) for n in counts], 'count control')
    rows = sample['pair_coordinates']
    check_pairs(masks, rows)
    result = {}
    for name in ('measured','counts_only'):
        v = f[name]
        check(predict(v['active']) == v['order'], 'frozen prediction differs')
        result[name] = positions(v['order'],rows)
    result['disagree'] = positions(f['measured']['order'],f['counts_only']['order'])
    result['common_planes'] = len(common_planes(masks,rows,5))
    result['observed_local'] = [[k for group,k in rows if group == g] for g in range(3)]
    return result


def weave(queues, mode):
    """One entry per nonempty queue per round. Initial priority is held across rounds."""
    check(queues and any(queues), 'empty queues')
    order = list(range(len(queues)))
    if mode == 'rotate':
        start = max(order,key=lambda i:len(queues[i]))
        order = order[start:] + order[:start]
    elif mode == 'longest':
        order.sort(key=lambda i:-len(queues[i]))
    else:
        check(mode == 'natural', 'unknown model')
    return [queues[i][j] for j in range(max(map(len,queues))) for i in order if j < len(queues[i])]


def grouped(masks, t2p, mode):
    """A fitted candidate, never a chiplet or per-SM physical address assignment."""
    check(len(t2p) in (4,5,6) and all(type(v) is int and 0 <= v < 3 for v in t2p),
          'unsupported PES labels')
    streams = []
    virtual = {}
    for g,m in enumerate(masks):
        check(m < 1<<len(t2p), 'bit beyond the supplied grouping')
        queues = [[] for _ in range(max(t2p)+1)]
        for k,p in enumerate(enabled(m)):
            queues[t2p[p]].append((g,k))
        for rank,pair in enumerate(weave(queues,'natural')):
            virtual[pair] = rank
        streams.append(weave(queues,mode))
    order = weave(streams,mode)
    return [list(pair) for pair in order], [virtual[pair] for pair in order]


def compare(masks, pairs, sample):
    check_pairs(masks,pairs)
    out = {}
    v = sample['virtual']
    for mode in ('rotate','longest'):
        ranked, ids = grouped(masks,sample['tpc_to_pes'],mode)
        by_pair = {tuple(p):i for p,i in zip(ranked,ids)}
        out[mode] = dict(pair_errors=errors(ranked,pairs),
                         virtual_errors=None if v is None else errors([by_pair[tuple(p)] for p in pairs],v))
    return out


def inverse(pairs, shorts, width, t2p, mode):
    """Positions compatible with the observed pair sequence, conditioned on a model."""
    full = (1<<width)-1
    groups = len({g for g,k in pairs})
    check(0 < shorts <= 3 and shorts < groups and width == len(t2p), 'unexpected search')
    fits = []
    for missing in product(range(width), repeat=shorts):
        masks = [full ^ (1<<p) for p in missing] + [full]*(groups-shorts)
        if grouped(masks,t2p,mode)[0] == pairs:
            fits.append(list(missing))
    return fits


def distinguish():
    """Conditional signatures for existing AD102 masks, without assigning logical GPC IDs."""
    reports = []
    t2p = read(EVIDENCE)[4]['tpc_to_pes']
    for s in read('references/community/gr-followup.json'):
        if s['arch'] != 'AD102':
            continue
        active = [63 ^ v for i,v in enumerate(s['status']) if not (s['stat_gpc'] >> i)&1]
        check(sorted(m.bit_count() for m in active) == [5,5]+[6]*9, 'unexpected 4090 profile')
        short = [m for m in active if m.bit_count()==5]
        # Filtering the interleaved stream back down to a single group preserves its order.
        options = {}
        for mode in ('rotate','longest'):
            options[mode] = sorted([[k for _,k in grouped([m],t2p,mode)[0]] for m in short])
        reports.append(dict(source=s['source'], masks=short, predicted=options,
                            distinguishes=options['rotate'] != options['longest']))
    return reports


def replay():
    f = read(GA106)
    for name,digest in [(GA106,PIN), ('tools/tpc_rank.py',f['rule_sha256'])]:
        check(sha256((ROOT/name).read_bytes().replace(b'\r\n',b'\n')).hexdigest()==digest, 'changed forecast')
    data = read(EVIDENCE)
    check([s['arch'] for s in data] == ['AD104','GA104','TU116','GA102','AD102','GA106'], 'source order')
    target = data[-1]
    result = frozen(f,target)
    previous = read(TEXT)+read(BOOTS)
    fixed = {s['arch']:s['active'] for s in read(PREDICTIONS)['cases']}
    fits = {}
    for r,extra in zip(previous,data[:-1]):
        a = r['arch']
        check(a == extra['arch'] and (extra['virtual'] is None) == (a in fixed), 'field availability')
        masks = fixed[a] if a in fixed else r['tpc_masks']
        fits[a] = compare(masks,r['pair_coordinates'],extra)
    fits['GA106'] = compare(f['measured']['active'],target['pair_coordinates'],target)
    prior = observation()
    # Borrow the six-position grouping from the external 4090. It was not read on the local card.
    borrowed = data[4]['tpc_to_pes']
    check(borrowed == [0,0,1,1,2,2], 'unexpected external AD102 grouping')
    fitted = dict(local=compare([62,62,62,63,63,63],prior,data[4]),external=fits)
    possible = {}
    for mode in ('rotate','longest'):
        possible[mode] = dict(ga106=inverse(target['pair_coordinates'],1,5,target['tpc_to_pes'],mode),
                              local=inverse(prior,3,6,borrowed,mode))
    return result, fitted, possible


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check',action='store_true')
    p.add_argument('--verify-files',type=Path)
    args = p.parse_args()
    if args.verify_files:
        verify(args.verify_files)
    result, fitted, inverse_results = replay()
    print('Frozen GA106 errors and row constraints',result)
    print('Post-hoc model agreement',fitted)
    print('Candidate gaps under each fitted model',inverse_results)
    cases = distinguish()
    check([s['distinguishes'] for s in cases] == [True,True,False], 'new signature outcome')
    print('Conditional AD102 discriminators', [s['masks'] for s in cases if s['distinguishes']])
    check(result['measured']==[0,1,2,5,8,11] and result['counts_only']==[2,5,8,11]
          and result['common_planes']==0, 'different holdout outcome')
    check(all(s['pair_errors']==0 and s['virtual_errors'] in (None,0)
              for test in [fitted['local'],*fitted['external'].values()] for s in test.values()),
          'model no longer matches')
    expected = dict(ga106=[[2],[3]],local=list(map(list,product((0,1),repeat=3))))
    check(all(v == expected for v in inverse_results.values()), 'inverse differs')


if __name__ == '__main__':
    main()
