"""Join affinity and CUPTI inside one process. Comparison to prior runs is optional."""
import argparse
from collections import Counter
import json
from pathlib import Path

if __package__:
    from .replay_green import ROOT, analyze_run, extract, require
    from .replay_affinity import replay as replay_affinity
else:
    from replay_green import ROOT, analyze_run, extract, require
    from replay_affinity import replay as replay_affinity

OUT = ROOT/'experiments/affinity-bound.json'


def derive(run):
    rows = run['observations']
    probes = [r for r in rows if 'bound' in r]
    base = analyze_run('trace', [r for r in rows if 'bound' not in r])
    jobs = {r['partition']:r for r in rows if 'partition' in r}
    require([r['bound'] for r in probes] == list(range(len(base['pairs']))), 'missing or reordered label run')
    pairs = []
    for p in probes:
        i = p['bound']
        require(jobs[i]['context'] == p['context'], 'changed context')
        require(type(p['label']) is int and 0 <= p['label'] < 0xffffffff, 'invalid affinity')
        ids = p['sm_per_block']
        require(len(ids) == 256 and p['threads'] == len(ids)*32 and
                all(type(s) is int for s in ids) and set(ids) == base['sm_by_part'][i], 'SM coverage')
        pairs.append(dict(logical_tpc=base['tpc_by_part'][i], affinity=p['label'], sm_ids=sorted(set(ids)),
                          blocks_per_sm=[ids.count(s) for s in sorted(set(ids))]))
    sizes = Counter(r['affinity'] for r in pairs)
    return dict(rows=sorted(pairs, key=lambda r: r['logical_tpc']), sm_count=len(base['control']),
                affinity_counts_tpc=sorted([k, v] for k, v in sizes.items()),
                affinity_threads=sum(p['threads'] for p in probes), probe_threads=base['samples'],
                launches=len(probes)+base['launches'], activities=base['activities'],
                physical_gpc_numbers=None, confirmed_recovery=False)


def from_capture(folder):
    mode, run = extract(folder)
    require(mode == 'bound', 'expected bound run')
    return dict(run=run, summary=derive(run))


def replay(saved):
    result = derive(saved['run'])
    require(result == saved['summary'], 'summary mismatch')
    return result


def compare(saved, control):
    result = replay(saved)
    prior = replay_affinity(control)
    require(saved['run']['build']['image_sha256'] == control['build']['affinity_sha256'], 'kernel differs')
    by_tpc = {t: g for g in prior['groups'] for t in g['logical_tpcs']}
    # Check actual pairs separately. A group match alone would miss within-group swaps.
    records = json.loads((ROOT/'experiments/green-map.json').read_bytes())
    sm_map = {r['logical_tpc']:r['sm_ids'] for r in records['summary']['rows']}
    return dict(checked=len(result['rows']), matches=sum(
        r['logical_tpc'] in by_tpc and r['affinity'] == by_tpc[r['logical_tpc']]['affinity']
        and sm_map[r['logical_tpc']] == r['sm_ids'] for r in result['rows']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', type=Path)
    parser.add_argument('--file', type=Path, default=OUT)
    parser.add_argument('--compare', action='store_true')
    parser.add_argument('--local', action='store_true')
    args = parser.parse_args()
    if args.record:
        extract_data = from_capture(args.record)
        with args.file.open('x', encoding='utf8', newline='\n') as f:
            json.dump(extract_data, f, separators=(',', ':'))
            f.write('\n')
    saved = json.loads(args.file.read_bytes())
    result = replay(saved)
    print('Same-stream replay', {k:v for k,v in result.items() if k != 'rows'})
    if args.local:
        paths = (ROOT/'dumps').glob('green-*/meta.json')
        require(any(from_capture(p.parent) == saved for p in paths if
                    json.loads(p.read_bytes()).get('mode') == 'bound'
                    and json.loads(p.read_bytes()).get('rc') == 0), 'capture missing')
    if args.compare:
        print('Across captures', compare(saved, json.loads((ROOT/'experiments/affinity.json').read_bytes())))


if __name__ == '__main__':
    main()
