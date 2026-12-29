"""Infer clock groups from relative intervals, then compare to the CUPTI map."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import sys

if __package__:
    from .replay_green import ROOT, require, summarize
else:
    from replay_green import ROOT, require, summarize

OUT = ROOT / 'experiments/clock-groups.json'
MAP = ROOT / 'experiments/green-map.json'
COLUMNS = ['sm', 'cta', 'global_start', 'global_end', 'clock_start', 'clock_end']


def classify(rows):
    """Group positive overlaps. Reject chains without a shared witness."""
    require(rows and all(len(row) == 6 and all(type(v) is int and v >= 0 for v in row)
                         and row[2] < row[3] and row[4] < row[5] for row in rows), 'invalid interval')
    require(len(rows) == len({r[0] for r in rows}) == len({r[1] for r in rows}), 'duplicate ID')
    span = min(r[3] for r in rows) - max(r[2] for r in rows)
    require(span > 0, 'no global overlap')
    clusters, gaps, last = [], [], None
    for sm, cta, g0, g1, c0, c1 in sorted(rows, key=lambda r: r[4]):
        if last is not None:
            require(c0 != last, 'touching clock intervals')
        if last is None or c0 > last:
            if last is not None:
                gaps.append(c0 - last)
            clusters.append([])
        clusters[-1].append((sm, c0, c1))
        last = max(last or 0, c1)
    widths = [min(r[2] for r in cl) - max(r[1] for r in cl) for cl in clusters]
    require(min(widths) > 0, 'clock component lacks common overlap')
    return dict(groups=sorted(sorted(s for s, x, y in cl) for cl in clusters),
                global_overlap=span, min_clock_overlap=min(widths), min_clock_gap=min(gaps, default=None))


def infer(profiles):
    """No CUPTI, prior labels, assumed number of GPCs or gap threshold."""
    require(len(profiles) == 2 and len({p['blocks'] for p in profiles}) == 2, 'need two geometries')
    results, total = [], 0
    for p in profiles:
        require(len(p['runs']) == 12 and p['sm_count'] in (66, 68), 'capture size')
        for run in p['runs']:
            require(len(run) == p['sm_count'] and all(r[1] < p['blocks'] for r in run), 'coverage')
            results.append(classify(run))
            total += p['blocks']
    require(all(r['groups'] == results[0]['groups'] for r in results), 'partition varies across launches')
    return dict(groups=results[0]['groups'], launches=len(results), blocks_recorded=total,
                blocks_retained=sum(len(run) for p in profiles for run in p['runs']),
                min_global_overlap=min(r['global_overlap'] for r in results),
                min_clock_overlap=min(r['min_clock_overlap'] for r in results),
                min_clock_gap=min((r['min_clock_gap'] for r in results if r['min_clock_gap'] is not None),
                                  default=None))


def evaluate(profiles, baseline):
    report = infer(profiles)
    groups = report['groups']
    membership = {s: i for i, group in enumerate(groups) for s in group}
    combinations = list(itertools.combinations(sorted(membership), 2))
    def errors(fn):
        return sum((membership[a] == membership[b]) != (fn(a) == fn(b)) for a, b in combinations)
    counts = [errors(lambda s: (s//2) % m) for m in range(1, 1+len(membership)//2)]
    report.update(sm_pairs_tested=len(combinations), mismatches_by_modulus=counts,
                  moduli=[i+1 for i, e in enumerate(counts) if not e],
                  sm_mod_6_errors=errors(lambda s: s % 6),
                  sm_div_11_errors=errors(lambda s: s // 11))
    base = summarize(baseline['runs'])
    require(base == baseline['summary'] and
            {s for row in base['rows'] for s in row['sm_ids']} == set(membership), 'baseline mismatch')
    tpcs = [[] for group in groups]
    split = []
    for row in sorted(base['rows'], key=lambda r: r['logical_tpc']):
        a, b = row['sm_ids']
        if membership[a] != membership[b]:
            split.append(row['logical_tpc'])
        else:
            tpcs[membership[a]].append(row['logical_tpc'])
    report.update(tpcs_by_clock_group=tpcs, logical_tpcs_straddling_groups=split,
                  physical_gpc_numbers=None, confirmed_recovery=False)
    return report


def capture(folder):
    import numpy as np
    sys.path.insert(0, str(ROOT))
    from benchmarks.clock_groups import check, PTX, PROFILES
    meta = json.loads((folder/'meta.json').read_bytes())
    raw = (folder/'timing.bin').read_bytes()
    n, blocks, reps = (meta[k] for k in ('sm_count', 'blocks', 'reps'))
    profiles = [s for b, s, r in PROFILES.values() if (b, r) == (blocks, reps)]
    require(len(profiles) == 1 and hashlib.sha256(raw).hexdigest() == meta['timing_sha256'], 'capture digest')
    steps, = profiles
    ptx = PTX.replace(b'%k,2048', b'%k,' + str(steps).encode('ascii'))
    require(hashlib.sha256(ptx).hexdigest() == meta['ptx_sha256'], 'PTX digest')
    require(meta['before']['driver'] == meta['after']['driver'] and all(
        meta[k]['device'].lower() == '0x268910de' for k in ('before', 'after')), 'adapter mismatch')
    runs = []
    for mat in np.frombuffer(raw, dtype='<u8').reshape(reps, blocks, 6):
        sm = check(mat, n, steps)
        # Stable minimum by (global_start, block_index). Subtract a separate
        # common origin from each counter to avoid publishing absolute clocks.
        first = {}
        for i in sorted(range(blocks), key=lambda k: int(mat[k, 0])):
            first.setdefault(int(sm[i]), i)
        g, c = int(mat[:, 0].min()), int(mat[:, 2].min())
        runs.append([[s, i, int(mat[i, 0])-g, int(mat[i, 1])-g, int(mat[i, 2])-c, int(mat[i, 3])-c]
                     for s, i in sorted(first.items())])
    return dict(sm_count=n, blocks=blocks, steps=steps, driver=meta['before']['driver'],
                temperatures_c=[meta[k]['temp_c'] for k in ('before', 'after')],
                ptx_sha256=meta['ptx_sha256'], runs=runs)


def replay(data, path=MAP):
    require(data['columns'] == COLUMNS, 'columns changed')
    result = evaluate(data['profiles'], json.loads(path.read_bytes()))
    require(result == data['summary'], 'summary mismatch')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', type=Path, nargs=2)
    parser.add_argument('--file', type=Path, default=OUT)
    parser.add_argument('--baseline', type=Path, default=MAP)
    parser.add_argument('--local', action='store_true')
    args = parser.parse_args()
    if args.record:
        profiles = [capture(f) for f in args.record]
        result = evaluate(profiles, json.loads(args.baseline.read_bytes()))
        with args.file.open('x', encoding='utf8', newline='\n') as f:
            json.dump(dict(columns=COLUMNS, profiles=profiles, summary=result), f, separators=(',', ':'))
            f.write('\n')
    saved = json.loads(args.file.read_bytes())
    print('Clock groups', replay(saved, args.baseline))
    if args.local:
        sources = list((ROOT/'dumps').glob('clocks-*/meta.json'))
        for p in saved['profiles']:
            require(any(capture(src.parent) == p for src in sources if
                        json.loads(src.read_bytes())['ptx_sha256'] == p['ptx_sha256']), 'missing capture')
        print('Matched original timing records')


if __name__ == '__main__':
    main()
