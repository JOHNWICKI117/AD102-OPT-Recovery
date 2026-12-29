"""Verify the mixed CUDA measurement on CPU or encode a new local capture."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

if __package__:
    from .replay_green import ROOT, analyze_run, extract, require, summarize
else:
    from replay_green import ROOT, analyze_run, extract, require, summarize

sys.path.insert(0, str(ROOT))
from benchmarks.partition_math import THREADS, WARPS, reference_data, summarize_output

OUT = ROOT / 'experiments/partition-math.json'
SCHEMA = 'partition-math-v1'
PRECISION_SCHEMA = 'partition-precision-v1'
SCHEMAS = {'math': SCHEMA, 'precision': PRECISION_SCHEMA}
DEFAULTS = {SCHEMA: OUT, PRECISION_SCHEMA: ROOT / 'experiments/partition-precision.json'}


def warp_code(part, raw, sms, *, mode='math'):
    """Each bit records which of the two observed SM IDs ran this one-warp CTA."""
    row = summarize_output(part, raw, mode=mode)
    if not row['ok'] and mode == 'precision':
        raise ValueError(f'partition {part} mismatch: {row}')
    require(row['ok'] and {s for s, n in row['hist']} == sms, f'partition {part} mismatch')
    ids = np.frombuffer(raw, dtype='<u4').reshape(WARPS, 32, 10)[:, :, 7]
    require(np.all(ids == ids[:, :1]), 'mixed SMs within a warp')
    upper = np.packbits(ids[:, 0] == max(sms), bitorder='little').tobytes()
    return dict(**row, upper_sm_bits=upper.hex())


def decode(part, code, sms, *, mode='math'):
    require(isinstance(code, str) and len(code) == WARPS // 4 and len(sms) == 2, 'invalid warp code')
    raw = bytes.fromhex(code)
    require(raw.hex() == code and len(raw) == WARPS // 8, 'noncanonical bitmap')
    selected = np.unpackbits(np.frombuffer(raw, dtype='u1'), bitorder='little')
    inp, expected, _ = reference_data(part, mode)
    buf = np.empty((WARPS, 32, 10), dtype='<u4')
    buf[:, :, :6] = expected
    buf[:, :, 6] = np.arange(THREADS).reshape(WARPS, 32)
    buf[:, :, 7:9] = np.asarray(sorted(sms), dtype='<u4')[selected, None, None]
    buf[:, :, 9] = part
    return inp.tobytes(), buf.tobytes()


def encode(run, io_hashes, *, folder=None, saved=None, mode='math'):
    """Recompute from actual bytes locally, or reconstruct all ten words in public replay."""
    require(mode in SCHEMAS, 'expected mixed arithmetic capture')
    require((folder is None) != (saved is None), 'choose exactly one source')
    a = analyze_run('trace', run['observations'])
    n = len(a['control'])
    groups = n // 2
    if folder is not None:
        inputs = (folder / 'input.bin').read_bytes()
        outputs = (folder / 'output.bin').read_bytes()
        require(len(inputs) == groups*THREADS*32 and len(outputs) == groups*THREADS*40,
                'unexpected input or output length')
    else:
        require(len(saved) == groups, 'wrong number of partitions')
    ih, oh = hashlib.sha256(), hashlib.sha256()
    rows = []
    for p in range(groups):
        sms = a['sm_by_part'][p]
        if folder is not None:
            inp = inputs[p*THREADS*32:(p+1)*THREADS*32]
            out = outputs[p*THREADS*40:(p+1)*THREADS*40]
            require(inp == reference_data(p, mode)[0].tobytes(), f'input {p} mismatch')
        else:
            inp, out = decode(p, saved[p]['upper_sm_bits'], sms, mode=mode)
        ih.update(inp)
        oh.update(out)
        rows.append(dict(logical_tpc=a['tpc_by_part'][p], **warp_code(p, out, sms, mode=mode)))
    require(io_hashes == {'input.bin': ih.hexdigest(), 'output.bin': oh.hexdigest()},
            'full I/O digest mismatch')
    counts = [threads // 32 for row in rows for sm, threads in row['hist']]
    total = groups * THREADS
    summary = dict(sm_count=n, groups=groups, min_warps_per_sm=min(counts),
                   max_warps_per_sm=max(counts), mixed_launches=groups,
                   control_and_probe_launches=a['launches'], matrix_tiles=groups*WARPS,
                   mma_values=4*total, fp32_fma_values=total, fp16_fma_values=2*total,
                   checked_values=7*total, bit_mismatches=0, sampled_id_changes=0,
                   physical_coordinates=None, confirmed_recovery=False)
    if mode == 'precision':
        summary['controls'] = {
            name: {metric: sum(row['controls'][name][metric] for row in rows)
                   for metric in ('different_from_expected', 'matching_observed')}
            for name in rows[0]['controls']
        }
    return dict(schema=SCHEMAS[mode], run=run, io_sha256=io_hashes, groups=rows, summary=summary)


def from_capture(folder):
    mode, run = extract(folder)
    meta = json.loads((folder / 'meta.json').read_bytes())
    return encode(run, meta['io_sha256'], folder=folder, mode=mode)


def replay(data):
    mode = next((key for key, schema in SCHEMAS.items() if data.get('schema') == schema), None)
    require(mode is not None, 'unknown arithmetic schema')
    again = encode(data['run'], data['io_sha256'], saved=data['groups'], mode=mode)
    require(data == again, 'inconsistent arithmetic record')
    return again['summary']


def compare(data, baseline):
    result = summarize(baseline['runs'])
    require(result == baseline['summary'], 'invalid baseline')
    previous = {r['logical_tpc']: r['sm_ids'] for r in result['rows']}
    measured = {r['logical_tpc']: [sm for sm, count in r['hist']] for r in data['groups']}
    return dict(same_logical_map=previous == measured,
                shared_pairs=sum(previous.get(tpc) == pair for tpc, pair in measured.items()))


def save(data, out):
    with out.open('x', encoding='utf8', newline='\n') as f:
        json.dump(data, f, indent=2)
        f.write('\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', type=Path, help='encode a new capture directory')
    parser.add_argument('--file', type=Path, help='custom destination or existing record of either schema')
    parser.add_argument('--local', action='store_true', help='also compare original raw files')
    parser.add_argument('--compare', type=Path, action='append', default=[])
    args = parser.parse_args(argv)
    path = args.file or OUT
    if args.record:
        result = from_capture(args.record)
        path = args.file or DEFAULTS[result['schema']]
        save(result, path)
    data = json.loads(path.read_bytes())
    print('Reconstructed', replay(data))
    if args.local:
        paths = [p.parent for p in (ROOT / 'dumps').glob('green-*/meta.json')
                 if json.loads(p.read_bytes()).get('io_sha256') == data['io_sha256']]
        require(any(from_capture(p) == data for p in paths), 'original raw capture not found')
        print('Matched original input and output bytes')
    for path in args.compare:
        print(path.name, compare(data, json.loads(path.read_bytes())))


if __name__ == '__main__':
    main()
