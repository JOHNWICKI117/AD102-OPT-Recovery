"""Rebuild every lane of the SM89 affinity experiment, then compare clock and CUPTI groups."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

if __package__:
    from .replay_green import ROOT, require, summarize
    from .replay_clocks import replay as replay_clocks
else:
    from replay_green import ROOT, require, summarize
    from replay_clocks import replay as replay_clocks

OUT = ROOT/'experiments/affinity.json'
SCHEDULE = [('lane', 2048), ('affinity', 2048), ('affinity', 4096), ('affinity', 3072), ('lane', 4096)]
ENTRY = struct.Struct('<IIII')


def unpack_run(run, count):
    """Rebuild the output in block and lane order without a driver or NumPy."""
    values = {}
    for sm, blocks, observed in run['rows']:
        require(type(sm) is int and 0 <= sm < 255 and sm not in values, 'SM label')
        require(type(blocks) is int and blocks > 0, 'block count')
        if run['mode'] == 'lane':
            require(observed == [], 'unexpected affinity labels in control')
            values[sm] = None
        else:
            require(run['mode'] == 'affinity' and len(observed) == 1 and type(observed[0]) is int
                    and 0 <= observed[0] < 0xffffffff, 'unstable affinity')
            values[sm] = observed[0]
    which = bytes.fromhex(run['sm_by_block_hex'])
    require(which.hex() == run['sm_by_block_hex'] and len(which) == run['blocks'], 'bad block stream')
    require(len(values) == count and set(which) == set(values), 'missing SM coverage')
    require(all(which.count(sm) == blocks for sm, blocks, labels in run['rows']), 'histogram mismatch')
    out = bytearray(ENTRY.size * 32 * len(which))
    for block, sm in enumerate(which):
        label = values[sm]
        for lane in range(32):
            i = 32 * block + lane
            ENTRY.pack_into(out, i*ENTRY.size, i, sm, lane if label is None else label, sm)
    require(hashlib.sha256(out).hexdigest() == run['sha256'], 'output digest mismatch')
    return values, out


def derive(data):
    n, runs = data['sm_count'], data['runs']
    require(type(n) is int and n in (66, 68), 'SM count')
    require([(r['mode'], r['blocks']) for r in runs] == SCHEDULE, 'schedule mismatch')
    readings = [unpack_run(r, n)[0] for r in runs]
    require(all(row.keys() == readings[0].keys() for row in readings), 'different SM sets')
    require(readings[1] == readings[2] == readings[3], 'affinity changed')
    observed = readings[1]
    by_label = {key: sorted(s for s in observed if observed[s] == key) for key in sorted(set(observed.values()))}
    timing = replay_clocks(json.loads((ROOT/'experiments/clock-groups.json').read_bytes()))
    clusters = timing['groups']
    require(sorted(by_label.values()) == clusters, 'clock disagreement')
    tpcs = {a: [] for a in by_label}
    for suite in ['green-map', 'green-repeat']:
        saved = json.loads((ROOT/f'experiments/{suite}.json').read_bytes())
        control = summarize(saved['runs'])
        require(control == saved['summary'] and control['sm_count'] == n, 'invalid CUDA comparison')
        labels = {a: [] for a in by_label}
        for row in sorted(control['rows'], key=lambda r: r['logical_tpc']):
            x, y = row['sm_ids']
            require(x in observed and y in observed and observed[x] == observed[y], 'pair split')
            labels[observed[x]].append(row['logical_tpc'])
        if suite == 'green-map':
            tpcs = labels
        else:
            require(tpcs == labels, 'CUPTI label differences')
    groups = [dict(affinity=a, sm_ids=ids, logical_tpcs=tpcs[a], clock_group=clusters.index(ids))
              for a, ids in by_label.items()]
    logical_order = [t for group in groups for t in group['logical_tpcs']]
    return dict(groups=groups, sm_count=n, affinity_launches=3, lane_controls=2,
                affinity_threads=sum(b*32 for m, b in SCHEDULE if m == 'affinity'),
                control_threads=sum(b*32 for m, b in SCHEDULE if m == 'lane'),
                reconstructed_bytes=sum(b*32*ENTRY.size for m, b in SCHEDULE),
                clock_launches=timing['launches'], sm_clock_disagreements=0,
                empirical_formula_mismatches=sum(a != (s//2+3) % 6 for s, a in observed.items()),
                contiguous_tpc_sequence=logical_order == list(range(n//2)),
                physical_gpc_numbers=None, confirmed_recovery=False)


def from_capture(folder):
    meta = json.loads((folder/'meta.json').read_bytes())
    require(all(meta[k]['device'].lower() == '0x268910de' for k in ('before', 'after'))
            and meta['before']['driver'] == meta['after']['driver'], 'device mismatch')
    data = dict(driver=meta['before']['driver'], sm_count=meta['sm_count'], build=meta['build'],
                temperatures_c=[meta[k]['temp_c'] for k in ('before', 'after')], runs=meta['runs'])
    for i, r in enumerate(data['runs']):
        raw = (folder/f'{i}.bin').read_bytes()
        require(len(raw) == r['blocks']*32*ENTRY.size, 'buffer size')
        r['sm_by_block_hex'] = bytes(ENTRY.unpack_from(raw, k*32*ENTRY.size)[1]
                                     for k in range(r['blocks'])).hex()
        require(unpack_run(r, data['sm_count'])[1] == raw, 'local byte mismatch')
    data['summary'] = derive(data)
    return data


def replay(data):
    actual = derive(data)
    require(actual == data['summary'], 'affinity summary mismatch')
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--check', action='store_true')
    action.add_argument('--record', type=Path)
    parser.add_argument('--file', type=Path, default=OUT)
    parser.add_argument('--local', action='store_true')
    args = parser.parse_args()
    if args.record:
        evidence = from_capture(args.record)
        with args.file.open('x', encoding='utf8', newline='\n') as f:
            json.dump(evidence, f, indent=2)
            f.write('\n')
    data = json.loads(args.file.read_bytes())
    result = replay(data)
    print('Affinity replay', result)
    if args.local:
        require(any(from_capture(p.parent) == data for p in (ROOT/'dumps').glob('affinity-*/meta.json')
                    if json.loads(p.read_bytes())['runs'][0]['sha256'] == data['runs'][0]['sha256']),
                'original capture missing')
        print('Matched original output bytes')


if __name__ == '__main__':
    main()
