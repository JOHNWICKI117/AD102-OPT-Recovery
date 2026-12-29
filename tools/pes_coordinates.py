"""Separate logical counts and physical-slot masks in six archived NVIDIA reports."""
import argparse
import json
from pathlib import Path
import re
from struct import unpack_from

if __package__:
    from .gr_order import ROOT, read, check
    from .grfs_extract import queries, response
    from .pes_trace import GA106, TEXT, BOOTS, PINS, verify
    from .bit_orders import samples
else:
    from gr_order import ROOT, read, check
    from grfs_extract import queries, response
    from pes_trace import GA106, TEXT, BOOTS, PINS, verify
    from bit_orders import samples


OUT = ROOT / 'references/community/pes-index.json'
# Two identical engine-array payloads per published file. Layout widths are
# version limits, not a count of GPCs implemented on these dies.
PPC = {'GA102': (222856, 594440), 'AD102': (214560, 576392), 'GA106': (230168, 641752)}
GROUPS = (0, 0, 1, 1, 2, 2, 0, 0, 0, 0)


def auxiliary(sm, count, width):
    """Keep only nonzero counts. The older seven-field records have no CPC field."""
    check(width in (7, 9) and len(sm) >= 2*width*count, 'invalid SM layout')
    return [sum(unpack_from('<H', sm, 2*(width*i+j))[0] != 0 for i in range(count))
            for j in range(4, min(width, 8))]


def trace_row(lines, end, index):
    """Pair an index summary with the two preceding full control responses."""
    row = re.fullmatch(r'index\s+(\d+): .*GR_GET_PPC_MASK st=(\w+) (\w+) '
                       r'\| PES_INFO st=(\w+) numPes=(\d+)', lines[end])
    check(row and int(row[1]) == index, 'bad index summary')
    ps, mask, cs, num = (int(x, 0) for x in row.groups()[1:])
    for line, cmd, status in [(lines[end-2], '20801233', ps), (lines[end-1], '20800168', cs)]:
        check(line.startswith(f'CTRL cmd=0x{cmd} status=0x{status:08x} '), 'status or command')
    if ps or cs:
        check(ps == cs == 31, 'unexpected status')
        return None
    ppc = unpack_from('<II', response(lines[end-2], 24), 16)
    g, count, active, width, *t2p = unpack_from('<14I', response(lines[end-1], 56))
    check(ppc == (index, mask) and (g, count) == (index, num), 'raw response mismatch')
    check(width == 6 and tuple(t2p) == GROUPS, 'position groups differ')
    return count, active, mask


def text_case(raw, record):
    lines = raw.decode('utf8').splitlines()
    indices = [i for i, line in enumerate(lines) if line.startswith('index ')]
    check(len(indices) == 16, 'probe coverage')
    rows = [trace_row(lines, end, j) for j, end in enumerate(indices)]
    valid = [x for x in rows if x is not None]
    check(rows == valid + [None]*(16-len(valid)), 'non-prefix successes')
    count, active, mask = zip(*valid)
    batch = queries(lines, record['lines']['batch']-1, 49)[33:]
    n = len(record['chiplets'])
    for j, (kind, status, index, _) in enumerate(batch):
        check((kind, status, index) == (4, 0 if j < n else 31, j), 'GRMGR status')
    sm = response(lines[record['lines']['sm_table']-2], 9240)
    return dict(arch=record['arch'], num=list(count), active=list(active), ppc=list(mask),
                failed=16-len(valid), logical_ppc=[v[-1] for v in batch[:n]],
                nonzero=auxiliary(sm, 2*sum(record['logical_counts']), 9))


def ppc_table(raw, offsets, entries):
    size = entries*4*8
    blocks = []
    for start in offsets:
        check(unpack_from('<I', raw, start-32)[0] == 0x20800a30 and
              unpack_from('<I', raw, start-24)[0] == size, 'wrong PPC tag or size')
        blocks.append(raw[start:start+size])
    check(len(blocks) == 2 and blocks[0] == blocks[1] and len(blocks[0]) == size,
          'PPC copies differ')
    check(not any(blocks[0][4*entries:]), 'extra engine data')
    return list(unpack_from(f'<{entries}I', blocks[0]))


def binary_case(raw, arch, tpcs):
    if arch == 'GA106':
        n, width, table, sm = 16, 9, 156792, 194728
    else:
        n, width = 12, 7
        table, sm = PINS[arch][3][0], PINS[arch][4][0]
    start = table + 8 + 12*n
    check(unpack_from('<10I', raw, start) == GROUPS, 'different position groups')
    return dict(arch=arch, num=list(unpack_from(f'<{n}I', raw, start+40)),
                ppc=ppc_table(raw, PPC[arch], n), nonzero=auxiliary(raw[sm:], 2*tpcs, width))


def extract(folder):
    # Validates the six pinned files and previously published projections first.
    verify(folder)
    records = read(TEXT) + read(BOOTS)
    new = read(GA106)
    texts = [text_case((folder/r['source'].split('/')[-1]).read_bytes(), r) for r in records[:3]]
    boots = [binary_case((folder/PINS[r['arch']][0]).read_bytes(), r['arch'], sum(r['logical_counts']))
             for r in records[3:]]
    return texts + boots + [binary_case((folder/new['file']).read_bytes(), 'GA106', sum(new['logical_counts']))]


def compare(data):
    records = read(TEXT) + read(BOOTS) + [read(GA106)]
    check(len(data) == len(records) == 6, 'source count')
    crossed, index_rows, failures, logical_rows, k_misses, v_misses = {}, 0, 0, 0, 0, 0
    cpc_rows = 0
    for r, old, obs in zip(data, records, samples()):
        die, masks, pairs, pes, virtual = obs
        check(r['arch'] == die and old.get('arch', 'GA106') == die, 'record order')
        n = len(masks)
        slots = old['gpc_mask']
        counts, ppc = r['num'], r['ppc']
        check(len(counts) == len(ppc) and slots.bit_count() == n and slots < 1 << len(ppc),
              'coverage')
        check(tuple(pes) == GROUPS[:len(pes)], 'inconsistent PES groups')
        expected = {i: sum(1 << v for v in {pes[b] for b in range(len(pes)) if (m >> b) & 1})
                    for i, m in (enumerate(old['by_slot']) if die == 'GA106' else old['physical_tpc'])}
        check(counts == [len(set(pes))]*n + [0]*(len(counts)-n), 'logical count support')
        check(ppc == [expected.get(i, 0) for i in range(len(ppc))], 'physical PPC support')
        check(r['nonzero'] == [0]*(3 if virtual is None else 4), 'auxiliary identifiers changed')
        if virtual is not None:
            cpc_rows += 2*len(pairs)
        if 'chiplets' in old:
            check(r['failed'] == 16-len(ppc) and r['active'] == ppc and
                  r['logical_ppc'] == [ppc[i] for i in old['chiplets']], 'PPC projection')
            failures += r['failed']
            logical_rows += n
        crossed[die] = [i for i, (count, active) in enumerate(zip(counts, ppc))
                        if count != active.bit_count()]
        index_rows += len(ppc)
        k_misses += sum(not (masks[g] >> k & 1) for g, k in pairs)
        if virtual is not None:
            v_misses += sum(not (masks[g] >> v & 1) for (g, _), v in zip(pairs, virtual))
    return dict(indices=index_rows, failed_probes=failures, grmgr=logical_rows,
                crossed=crossed, local_as_bit_errors=k_misses, virtual_as_bit_errors=v_misses,
                zero_cpc_rows=cpc_rows)


def replay(data):
    result = compare(data)
    check(result == dict(indices=65, failed_probes=23, grmgr=12,
                         crossed=dict(AD104=[1, 4], GA104=[0, 5], TU116=[],
                                      GA102=[], AD102=[0, 11], GA106=[]),
                         local_as_bit_errors=7, virtual_as_bit_errors=4, zero_cpc_rows=134),
          'unexpected coordinate result')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--record', type=Path)
    parser.add_argument('--verify-files', type=Path)
    args = parser.parse_args()
    if args.record:
        data = extract(args.record)
        replay(data)
        with OUT.open('x', encoding='utf8', newline='\n') as f:
            f.write('[\n  ' + ',\n  '.join(map(json.dumps, data)) + '\n]\n')
    data = read(OUT)
    if args.verify_files:
        check(extract(args.verify_files) == data, 'raw projection mismatch')
    print('PES coordinates', replay(data))
