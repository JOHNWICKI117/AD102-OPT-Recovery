"""Offline review of one reported TU104 trajectory. No device or network access."""
import argparse
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from math import comb
from pathlib import Path
import re

if __package__:
    from .gr_order import check, read
    from .paired_status import load_a, report as prior_pairs
else:
    from gr_order import check, read
    from paired_status import load_a, report as prior_pairs


RECORD = 'references/community/tu104-pair.json'
REV = '8cbb4c4f582e0aca918060cf17e769c10a8ea692'
LOG = 'evidence/flr_run3_loader.sanitized.log'
SUMMARY = {30: 'evidence/baseline_stock.json', 44: 'evidence/baseline_44sm_unlocked.json',
           48: 'evidence/baseline_48sm_unlocked.json'}
PINS = {
    'README.md': (21963, '96e3af076115d491abee72c774f2c889b3bc6b25cf2afd08efaa0a63f29abd81'),
    SUMMARY[30]: (1130, 'a82ebe42b3ce5387e8304582ceed242be3eead1fe70e3396838c5c47d5bc2e15'),
    SUMMARY[44]: (1111, '13786c75cb086804b1e25f5cb145cc1c8aab9e55e7a5391d759267db59728615'),
    SUMMARY[48]: (1114, 'f1021f6217e3011cedf53eb7e3a8c595321dae5c7076f4d9df19a07a277e505f'),
    LOG: (76674, '4c8a9a86727b0f423a0ed3e6ae7f91cfe07b2d9d4edd84db394e6783bb461945'),
}


def source(root, name):
    size, digest = PINS[name]
    with (root/name).open('rb') as f:
        raw = f.read(size+1)
    check(len(raw) == size and sha256(raw).hexdigest() == digest, 'source mismatch in '+name)
    return raw.decode('utf-8')


def mask_cells(rows, width=4):
    return {(g, t) for g, mask in enumerate(rows) for t in range(width) if mask & (1 << t)}


def decode(status, disabled):
    """Only the four positions in the selected die layout contribute to the count."""
    check(len(status) == 6 and all(type(x) is int and 0 <= x < 64 for x in status), 'STATUS')
    check(type(disabled) is int and 0 <= disabled < 64, 'group mask')
    return [0 if disabled & (1 << g) else 15 ^ (x & 15) for g, x in enumerate(status)]


def log_projection(text):
    lines = text.splitlines()
    snapshots = []
    # None of the three printed arrays supplies usable per-group counts.
    unit_rows = re.findall(r'\bGR_UNIT0\.\.5=\[([0-9a-fx,]+)\]', text)
    check(len(unit_rows) == 3 and all(len(row.split(',')) == 6 and
          all(int(x, 16) >> 16 == 0xbadf for x in row.split(',')) for row in unit_rows),
          'reassess group counts')
    for group_line, tpc_line, enum_line in [(468, 471, 469), (474, 474, None),
                                             (484, 487, 485), (558, 561, 559)]:
        g = re.search(r'\bSTAT_GPC=(0x[0-9a-f]+)\b', lines[group_line-1])
        s = re.search(r'\bSTAT_TPC0\.\.5=\[([0-9a-fx,]+)\]', lines[tpc_line-1])
        check(g and s, 'missing status fields')
        disabled = int(g[1], 16)
        raw = [int(x, 16) for x in s[1].split(',')]
        active = decode(raw, disabled)
        check(all(x & 48 == 48 for x in raw), 'different upper bits')
        ring = None
        if enum_line:
            enum = re.search(r'\bRING_ENUM_GPC=(0x[0-9a-f]+)\b', lines[enum_line-1])
            check(enum, 'missing group count')
            ring = int(enum[1], 16)
            check(ring == 6-disabled.bit_count(), 'inconsistent group count')
        snapshots.append(dict(line=tpc_line, group_off=disabled, status_low4=[x & 15 for x in raw],
                              active_masks=active, enumerated_groups=ring))
    return dict(shared_upper_mask=48, snapshots=snapshots)


def matrix(rows):
    check(len(rows) == 6, 'missing GPC')
    active, marked = [], []
    for row in rows:
        cells = re.findall(r'\[\s*(ON|OFF|DEF)\]', row)
        check(len(cells) == 4, 'unknown or missing cell')
        active.append(sum(1 << t for t, label in enumerate(cells) if label == 'ON'))
        marked.append(sum(1 << t for t, label in enumerate(cells) if label == 'DEF'))
    return dict(active_masks=active, def_labels=marked)


def summary(d, sm):
    diag, cuda = d['ssdiag'], d['cuda']
    rows = diag['gpc_rows']
    check(all(row.startswith(f'GPC{g} ') for g, row in enumerate(rows)), 'GPC order')
    m = matrix(rows)
    check(2*len(mask_cells(m['active_masks'])) == sm == diag['active_sms'] == 2*diag['active_tpcs']
          == cuda['driver_sm_count'] == cuda['distinct_smids'], 'count mismatch')
    check(cuda['smid_range'] == f'0..{sm-1}' and cuda['cuda_cores'] == 64*sm, 'SM summary')
    checks = ['sm_fp32_errors', 'sm_changed_id', 'wmma_max_err', 'wmma_nan_count']
    check(all(cuda[k] == 0 for k in checks), 'nonzero check')
    return dict(**m, driver_sms=sm, distinct_smids=cuda['distinct_smids'], zero_check_fields=len(checks),
                fp32_tflops=cuda['fp32_tflops'], fp32_mhz=cuda['fp32_clock_mhz'],
                wmma_tflops=cuda['wmma_fp16_f32_tflops'], wmma_mhz=cuda['wmma_clock_mhz'])


def extract(root):
    """Rebuild just the numerical projection from five externally supplied files."""
    lines = source(root, 'README.md').splitlines()
    rows = [line.split('|') for line in lines[54:60]]
    check(all(f'GPC{i}' in row[1] for i, row in enumerate(rows)), 'table order')
    table = {str(sm): matrix([row[i] for row in rows]) for i, sm in enumerate((30, 36, 44), 2)}
    rates = {}
    for label, line in zip(('stock', 'stock_oc', '36', '44'), lines[72:76]):
        numbers = re.findall(r'([\d.]+) TFLOPS', line)
        check(len(numbers) == 2, 'performance table')
        rates[label] = list(map(float, numbers))
    captures = {str(sm): summary(json.loads(source(root, name)), sm) for sm, name in SUMMARY.items()}
    for key in ('30', '44'):
        check(all(captures[key][k] == v for k, v in table[key].items()), 'table differs from JSON')
    return dict(source='https://github.com/Tamat21/tu104-gpc0-software-unlock/tree/'+REV,
                log=log_projection(source(root, LOG)), captures=captures, table_36=table['36'],
                readme_fp32_wmma_tflops=rates)


def split(before, after):
    """Keep group membership changes separate from changes in groups present at both ends."""
    check(len(before) == len(after) == 6 and all(type(m) is int and 0 <= m < 16
          for m in (*before, *after)), 'TU104 active masks')
    a, b = mask_cells(before), mask_cells(after)
    return dict(new_group=sorted(x for x in b-a if not before[x[0]]),
                continuing_group=sorted(x for x in b-a if before[x[0]]),
                lost=sorted(a-b))


def possibilities(must, may, groups, tpcs):
    """Count active sets between two bitmaps with exact positive-group and TPC totals."""
    check(len(must) == len(may) and all(type(a) is int and type(b) is int and
          0 <= a <= b < 64 and a & b == a for a, b in zip(must, may)), 'invalid bounds')
    dp = {(0, 0): 1}
    for a, b in zip(must, may):
        forced = a.bit_count()
        optional = b.bit_count()-forced
        step = {}
        for (g, n), count in dp.items():
            for k in range(optional+1):
                key = g+int(forced+k > 0), n+forced+k
                step[key] = step.get(key, 0) + count*comb(optional, k)
        dp = step
    return dp.get((groups, tpcs), 0)


def alternatives(start, end):
    zero = [0]*6
    same_five = [15 if x else 0 for x in start]
    return {
        '36_fixed_groups': possibilities(zero, same_five, 5, 18),
        '36_keep_start': possibilities(start, [15]*6, 5, 18),
        '36_subset_of_44': possibilities(zero, end, 5, 18),
        '36_between_endpoints': possibilities(start, end, 5, 18),
        '44_any': possibilities(zero, [15]*6, 6, 22),
        '44_keep_start': possibilities(start, [15]*6, 6, 22),
        '46_keep_44': possibilities(end, [15]*6, 6, 23),
    }


def ada_losses(start, *, on=(), off=(), row_counts=None):
    """Enumerate final 34-TPC masks on the SAME six groups, by lost initial members.

    Positions use the caller's own group numbers. An optional multiset of final
    counts constrains widths without assigning logical rows to physical slots.
    """
    check(len(start) == 6 and all(type(g) is int and 0 <= g < 12 and
          type(m) is int and 0 < m <= 63 for g, m in start.items()), 'group coordinates')
    space = {(g, t) for g in start for t in range(6)}
    initial = {(g, t) for g, t in space if start[g] & (1 << t)}
    check(len(initial) == 33, 'expected 33 TPCs')
    on, off = set(on), set(off)
    check(on | off <= space and not on & off, 'conflicting or untracked position')
    if row_counts is not None:
        check(len(row_counts) == 6 and all(type(x) is int and 1 <= x <= 6 for x in row_counts)
              and sum(row_counts) == 34, 'final counts')
        row_counts = sorted(row_counts)
    hist = [0, 0, 0]
    for pair in combinations(sorted(space-on), 2):
        missing = set(pair)
        if not off <= missing:
            continue
        if row_counts is not None:
            totals = [6-sum(g == i for i, _ in missing) for g in start]
            if sorted(totals) != row_counts:
                continue
        hist[len(initial & missing)] += 1
    return hist


def measured_ada():
    """Withhold all post STATUS cells except selected positions, then compare the full pair."""
    c = read('references/community/c-paired.json')['files']
    reports = {}
    for label, a, b in [('A', load_a('before'), load_a('after')),
                        ('C', c[0]['raw'], c[2]['raw'])]:
        check(a.get('STAT_GPC') == b.get('STAT_GPC'), 'group mask changed')
        def active(d):
            return {g: 63 ^ x for g, x in enumerate(d['STATUS'])
                    if x != 63 and not (d.get('STAT_GPC', 0) >> g & 1)}
        start, end = active(a), active(b)
        check(set(start) == set(end), 'different nonempty rows')
        universe = {(g, t) for g in start for t in range(6)}
        gaps = {(g, t) for g, t in universe if not start[g] >> t & 1}
        opt = {(g, t) for g, t in gaps if a['OPT'][g] >> t & 1}
        rec = {(g, t) for g, t in gaps if a['RECONF'][g] >> t & 1}
        check(len(opt) == 2 and len(rec) == 1 and opt | rec == gaps, 'initial layers')
        missing = {(g, t) for g, t in universe if not end[g] >> t & 1}
        check(missing == opt, 'full STATUS contradicts two remaining positions')
        reports[label] = dict(group_mask_available='STAT_GPC' in a, became_active=sorted(rec),
                              still_off=sorted(opt), only_new_on=sum(ada_losses(start, on=rec)),
                              only_one_off=sum(ada_losses(start, off=[min(opt)])),
                              both_off=ada_losses(start, off=opt))
    return reports


def ada_counts():
    # A hypothetical +1 within the same six active groups on each historical layout.
    out = {}
    for label in ('screenshot', 'local-history'):
        block = read('experiments/'+label+'.json')['blocks'][0]
        rows = block['rows']
        live = [r for r in rows if not r['whole_disabled']]
        check(len(live) == 6 and all(len(r['cells']) == 6 for r in live), 'AD102 shape')
        lower = [sum(1 << t for t, cell in enumerate(r['cells']) if cell == 'ON') for r in live]
        check(sum(x.bit_count() for x in lower) == 33, 'AD102 baseline')
        start = dict(zip([r['gpc'] for r in live], lower))
        all_masks = ada_losses(start)
        check([sum(all_masks), all_masks[0]] ==
              [possibilities(bound, [63]*6, 6, 34) for bound in ([0]*6, lower)], 'mask count')
        gaps = {(g, t) for g in start for t in range(6) if not start[g] >> t & 1}
        opt = {p for p in gaps if 'GPC%d.TPC%d' % p in block['opt_only']}
        rec = {p for p in gaps if 'GPC%d.TPC%d' % p in block['reconf_only']}
        check(len(opt) == 2 and len(rec) == 1 and opt | rec == gaps, 'archived labels')
        # Rows count previous ON positions lost. Columns count newly active former OPT positions.
        counts = [[0]*3 for _ in range(3)]
        for losses in range(3):
            for changed in combinations(sorted(gaps), losses+1):
                remaining = gaps-set(changed)
                outcomes = ada_losses(start, on=changed, off=remaining)
                check(sum(outcomes) == outcomes[losses], 'net change mismatch')
                counts[losses][len(opt.intersection(changed))] += outcomes[losses]
        check(list(map(sum, counts)) == all_masks, 'incomplete partition')
        out[label] = dict(all_masks=all_masks,
                          losses_by_new_opt_positions=counts,
                          two_short_groups=ada_losses(start, row_counts=[5, 5, 6, 6, 6, 6]))
    return out


def clock_test(sm, rate, mhz, ops):
    """Conditional dense peak. Also test nearest 0.01 TFLOPS and 1 MHz rounding."""
    check(sm > 0 and rate > 0 and mhz > 0 and ops in (128, 512, 1024), 'rate assumptions')
    required = Fraction(str(rate))*10**6/(sm*ops)
    low = required-Fraction(5000, sm*ops)
    return dict(min_mhz=round(float(required), 3), fraction_of_peak=round(float(required/mhz), 5),
                implied_flops_per_sm_cycle=round(float(required*ops/mhz), 3),
                exceeds_even_with_rounding=low > mhz+Fraction(1, 2))


def replay(data):
    states = data['log']['snapshots']
    check(len(states) == 4 and data['log']['shared_upper_mask'] == 48, 'log coverage')
    check([s['enumerated_groups'] for s in states] == [5, None, 6, 6], 'group evidence')
    for s in states:
        check(all(0 <= m < 16 for m in s['status_low4']) and
              decode(s['status_low4'], s['group_off']) == s['active_masks'], 'log projection')
    cap = data['captures']
    masks = {k: v['active_masks'] for k, v in cap.items()}
    start, mid, end = masks['30'], data['table_36']['active_masks'], masks['44']
    check([s['active_masks'] for s in states] == [start, end, end, end], 'endpoint agreement')
    check([s['status_low4'] for s in states][1:] == [states[1]['status_low4']]*3, 'late statuses')
    delta = split(start, end)
    check(delta == dict(new_group=[(0, i) for i in range(4)],
                        continuing_group=[(g, 0) for g in (1, 2, 3)], lost=[]), 'status changes')
    check(len(mask_cells(mid)) == 18 and sum(map(bool, mid)) == 5 and
          mask_cells(start) < mask_cells(mid) < mask_cells(end), 'intermediate table')
    check(cap['30']['def_labels'] == data['table_36']['def_labels'] == cap['44']['def_labels']
          == [0, 0, 0, 0, 1, 2], 'DEF labels')
    check(mask_cells(masks['48'])-mask_cells(end) == {(4, 0), (5, 1)}, '48 table')
    clocks = {}
    for key in ('30', '44', '48'):
        c = cap[key]
        n = int(key)
        check(2*len(mask_cells(masks[key])) == c['driver_sms'] == c['distinct_smids'] == n
              and c['zero_check_fields'] == 4, 'capture checks')
        clocks[key] = {k: clock_test(n, c[k+'_tflops'], c[k+'_mhz'], ops)
                       for k, ops in (('fp32', 128), ('wmma', 1024))}
        clocks[key]['wmma_512'] = clock_test(n, c['wmma_tflops'], c['wmma_mhz'], 512)
    rates = data['readme_fp32_wmma_tflops']
    labels = {k: [a for a, pair in rates.items() if pair == [v['fp32_tflops'], v['wmma_tflops']]]
              for k, v in cap.items()}
    check(labels == {'30': ['stock_oc'], '44': ['44'], '48': []}, 'benchmark pairing')
    ratios = {k: [round(b/a, 4) for a, b in zip(rates[k], rates['44'])]
              for k in ('stock', 'stock_oc', '36')}
    per_sm = [round(rates[b][1]*m/(rates[a][1]*n), 4)
              for a, b, m, n in [('stock', '36', 30, 36), ('36', '44', 36, 44)]]
    counts = alternatives(start, end)
    check(list(counts.values()) == [190, 10, 42, 1, 276, 36, 2], 'count ambiguity')
    reference = {k: dict(tpc=v['active_by_status'], opt=v['counts']['OPT'],
                         reconf=v['counts']['RECONF']) for k, v in prior_pairs()['results'].items()}
    return dict(tu104_delta=delta, possibilities=counts, ad102_six_fixed=ada_counts(),
                ad102_pairs=measured_ada(),
                rate_matches=labels, ratios_to_44=ratios, step_wmma_per_sm=per_sm,
                clock_tests=clocks, prior=reference,
                paired_tu104_per_tpc_opt=None, verified_ada_recovery=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--verify-files', type=Path, help='root of the pinned external evidence tree')
    args = parser.parse_args()
    data = read(RECORD)
    if args.verify_files:
        check(extract(args.verify_files) == data, 'source projection differs')
    print(json.dumps(replay(data), separators=(',', ':')))
