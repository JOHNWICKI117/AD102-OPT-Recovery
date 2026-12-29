"""Extract public topology numbers from one plain-text ssdiag report and compare GR orders."""
import argparse
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path
import re

if __package__:
    from .gr_order import analyze, check, read
else:
    from gr_order import analyze, check, read


WIDTHS = {'AD102': [6]*12, 'AD103': [6,6,6,4,6,6,6], 'GA102': [6]*7}
BOOT = {'AD102': '192', 'AD103': '193', 'GA102': 'b72'}


def extract(raw):
    check(0 < len(raw) <= 2_500_000, 'expected one short text export')
    enc = ('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else
           'utf-16-le' if b'\x00' in raw[:100] else 'utf-8-sig')
    text = raw.decode(enc).replace('\r\n', '\n')
    def fields(pattern):
        return re.findall(pattern, text, flags=re.MULTILINE | re.IGNORECASE)
    def one(pattern):
        matches = fields(pattern)
        check(len(matches) == 1, 'missing or repeated field ' + pattern)
        return matches[0]
    die, boot = one(r'TPC die:\s*(\w+)\s+\(PMC_BOOT_0=0x([a-f0-9]{8})\b')
    die = die.upper()
    check(die in WIDTHS and boot.lower().startswith(BOOT[die]), 'unverified die')
    mask = int(one(r'\bSTAT_GPC=0x([a-f0-9]{8})\b'), 16)
    topo = one(r'GR_TOPO_409604 0x[0-9a-f]{8} = 0x([0-9a-f]{8})\b')
    arrays = fields(r'\bSTATUS=\[([0-9a-fx, \t]+)\]')
    table = fields(r'^[ \t]*GPC(\d+)[ \t]+0x([a-f0-9]{8})(?:[ \t]+0x[a-f0-9]{8}){4}[ \t]*$')
    check(len(arrays) + bool(table) == 1, 'missing or ambiguous STATUS')
    if table:
        check([int(n) for n, v in table] == list(range(len(table))), 'STATUS slots')
        status = [int(v,16) for n, v in table]
    else:
        status = [int(v,16) for v in arrays[0].split(',')]
    rows = fields(r'^[ \t]*(?:unit(\d+)->)?GPC(\d+)[ \t]+UNITS 0x[a-f0-9]{8}=0x([a-f0-9]{8})'
                  r'[ \t]+tpc=(\d+)\b[^\n]*MYINDEX/GPCID\b')
    slots = [i for i in range(len(WIDTHS[die])) if not mask & (1 << i)]
    check([int(i or s) for i,s,w,c in rows] == list(range(len(slots))), 'dense GR row order')
    check([int(s) for i,s,w,c in rows] == slots, 'unexpected printed GPC labels')
    total, covered, expected = map(int, one(r'GR_UNIT_TPC sum=(\d+) \(readable (\d+)/(\d+) GPCs\)'))
    check(covered == expected == len(slots) == (int(topo,16) & 31), 'incomplete GR')
    warnings = fields(r'^[ \t]*TOPO WARN: GR unit GPC(\d+) TPC_COUNT=(\d+) != STATUS_OPT_TPC_GPC active=(\d+)\b')
    record = dict(arch=die, boot0_hex=boot.lower(), gr_topo_hex=topo.lower(), widths=WIDTHS[die],
                  stat_gpc=mask, status=status, units_words=[int(w,16) for i,s,w,c in rows],
                  printed_tpc_counts=[int(c) for i,s,w,c in rows],
                  reported_warnings=[list(map(int,row)) for row in warnings])
    result = analyze(record)
    check(sum(result['gr_counts']) == total, 'GR sum differs')
    return record


def fingerprint(s):
    return (s['arch'], s['stat_gpc'] & ((1 << len(s['widths']))-1),
            tuple(v & ((1 << w)-1) for v, w in zip(s['status'], s['widths'])),
            tuple(s['printed_tpc_counts']))


def replay(samples):
    used = {fingerprint(s) for s in read('references/community/gr-order.json')}
    records = []
    for row in samples:
        check(row['widths'] == WIDTHS[row['arch']] and row['boot0_hex'].startswith(BOOT[row['arch']]), 'geometry')
        result = analyze(row)
        check(len(result['enabled_slots']) == (int(row['gr_topo_hex'],16) & 31), 'group count')
        key = fingerprint(row)
        check(key not in used, 'duplicate topology')
        used.add(key)
        records.append(result)
    return records


def common_orders(records, size=12):
    """Count full slot orders after skipping each record's disabled slots independently."""
    check(records and type(size) is int and 0 < size <= 12, 'order input')
    rules = []
    for r in records:
        slots = r['enabled_slots']
        check(slots == sorted(set(slots)) and all(0 <= x < size for x in slots), 'slot set')
        check(len(slots) == len(r['status_counts']) == len(r['gr_counts']), 'incomplete count vectors')
        rules.append((sum(1 << x for x in slots), dict(zip(slots, r['status_counts'])), r['gr_counts']))

    @lru_cache(None)
    def visit(used):
        if used == (1 << size)-1:
            return 1
        total = 0
        for x in range(size):
            if used & (1 << x):
                continue
            if all(x not in counts or counts[x] == target[(used & active).bit_count()]
                   for active, counts, target in rules):
                total += visit(used | (1 << x))
        return total

    return visit(0)


def order_test(records):
    subset = [r for r in records if r['arch'] == 'AD102']
    check(len(subset) == 3, 'expected three AD102 field records')
    return {''.join('ABC'[i] for i in ids): common_orders([subset[i] for i in ids])
            for k in (1, 2, 3) for ids in combinations(range(3), k)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group()
    g.add_argument('--extract', type=Path)
    g.add_argument('--check', action='store_true')
    args = p.parse_args()
    if args.extract:
        with args.extract.open('rb') as file:
            print(json.dumps(extract(file.read(2_500_001)),indent=2))
        return
    records = replay(read('references/community/gr-followup.json'))
    check(len(records) == 5 and all(s['ascending_model_match'] for s in records), 'published result changed')
    check([len(r['mismatch_rows']) for r in records] == [4,4,0,0,3], 'warning count')
    totals = order_test(records)
    check(all(n == (8709120 if len(key) == 1 else 0) for key,n in totals.items()), 'order counts differ')
    print('GR follow-up verified 5 distinct field vectors, 11 positional warnings. Full orders', totals)


if __name__ == '__main__':
    main()
