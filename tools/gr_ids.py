"""Test whether printed GR identification words locate a changed STATUS slot. Offline only."""
import argparse
from collections import Counter
from itertools import permutations, product
import json
from pathlib import Path
import re

if __package__:
    from .gr_followup import extract, fingerprint, WIDTHS, BOOT
    from .gr_order import analyze, check, read
else:
    from gr_followup import extract, fingerprint, WIDTHS, BOOT
    from gr_order import analyze, check, read


def extract_ids(raw):
    """Bind each identification word to its own UNITS line, never to a printed arrow."""
    sample = extract(raw)
    encoding = ('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else
                'utf-16-le' if b'\x00' in raw[:100] else 'utf-8-sig')
    lines = raw.decode(encoding).splitlines()
    rows = [s for s in lines if re.match(r'^\s*(?:unit\d+->)?GPC\d+\s+UNITS\b', s, re.I)]
    check(len(rows) == len(sample['units_words']), 'missing or extra GR rows')
    ids = []
    for i, line in enumerate(rows):
        units = re.findall(r'\bUNITS 0x([a-f0-9]{8})=0x([a-f0-9]{8})\b', line, re.I)
        labels = re.findall(r'\bMYINDEX/GPCID 0x([a-f0-9]{8})=0x([a-f0-9]{8})\b', line, re.I)
        check(len(units) == len(labels) == 1 and line.upper().count('MYINDEX/GPCID') == 1,
              'missing or repeated MYINDEX/GPCID')
        addr, word = [int(v,16) for v in units[0]]
        tag_addr, tag = [int(v,16) for v in labels[0]]
        # These are the printed window offsets for this report format. No MMIO access.
        check(addr == 0x502608 + i*0x8000 and tag_addr == addr+0x10 and
              sample['units_words'][i] == word, 'unexpected GR window pairing')
        ids.append(tag)
    summaries = [s for s in lines if re.match(r'^\s*GPC_RS_MAP 0x', s, re.I)]
    check(len(summaries) == 1, 'missing or repeated map summary')
    parsed = re.search(r'\(12 entries\): nonzero=(\d+)/12 (?:\(all zero\)$|readable=(\d+)/12 unreadable=(\d+)/12\b)',
                       summaries[0].rstrip())
    check(parsed, 'unsupported map summary')
    n, good, bad = parsed.groups()
    check((good is None and int(n) == 0) or
          (good is not None and int(good) + int(bad) == 12), 'inconsistent map coverage')
    sample.update(id_words=ids, map_nonzero=int(n), map_unreadable=int(bad or 0))
    inspect(sample)
    return sample


def inspect(s):
    check(s['widths'] == WIDTHS[s['arch']] and s['boot0_hex'].startswith(BOOT[s['arch']]), 'geometry')
    r = analyze(s)
    ids = s['id_words']
    check(len(ids) == len(r['gr_counts']) == (int(s['gr_topo_hex'],16) & 31), 'identifier coverage')
    check(all(type(x) is int and 0 <= x < 0x80000000 for x in ids), 'unreadable or unsupported ID')
    n, missing = s['map_nonzero'], s['map_unreadable']
    check(type(n) is type(missing) is int and 0 <= n <= 12-missing <= 12, 'map coverage')
    slots = dict(zip(r['enabled_slots'], r['status_counts']))
    # Numerical comparisons only. No field layout or semantic meaning is assumed.
    lanes = []
    for shift in (0, 8):
        numbers = [(v >> shift) & 255 for v in ids]
        lanes.append(dict(outside=[i for i,x in enumerate(numbers) if x not in slots],
                          wrong_count=[i for i,x in enumerate(numbers)
                                       if x in slots and slots[x] != r['gr_counts'][i]],
                          distinct=len(set(numbers)) == len(numbers)))
    return dict(rows=len(ids), dense=all(x == i*0x101 for i,x in enumerate(ids)), lanes=lanes)


def assignments(r):
    """Enumerate small count-compatible dense-row to STATUS-slot bijections."""
    slots = r['enabled_slots']
    counts = dict(zip(slots, r['status_counts']))
    check(0 < len(slots) <= 7 and len(counts) == len(slots) and r['same_multiset'], 'small matched groups only')
    return {order for order in permutations(slots) if [counts[k] for k in order] == r['gr_counts']}


def transition(before, after):
    a, b = map(analyze, (before, after))
    check(before['arch'] == after['arch'] and before['widths'] == after['widths'] and
          a['enabled_slots'] == b['enabled_slots'] and len(a['enabled_slots']) <= 6,
          'expected the same small slot set')
    def gain(v, w):
        delta = [y-x for x,y in zip(v,w)]
        check(delta.count(1) == 1 and sum(abs(d) for d in delta) == 1, 'expected a single gain')
        return delta.index(1)
    row = gain(a['gr_counts'], b['gr_counts'])
    slot = a['enabled_slots'][gain(a['status_counts'], b['status_counts'])]
    left, right = assignments(a), assignments(b)
    moves, unrelated = Counter(), Counter()
    for pre, post in product(left, right):
        distance = sum(x != y for x,y in zip(pre,post))
        moves[distance] += 1
        if slot not in (pre[row], post[row]):
            unrelated[distance] += 1
    return dict(row=row, slot=slot, before=len(left), after=len(right), pairs=len(left)*len(right),
                stable=len(left & right), stable_targets=sorted({m[row] for m in left & right}),
                distances=dict(sorted(moves.items())), neither=dict(sorted(unrelated.items())))


def check_planes(before, after, slot):
    fields = {'STATUS', 'OPT', 'CTRL', 'DEFECTIVE', 'DISABLE_CP', 'RECONF', 'OVR',
              'STAT_GPC', 'OPT_GPC_DISABLE', 'OPT_GPC_DEFECTIVE'}
    check(set(before) == set(after) == fields, 'incomplete pair')
    check([before[k][slot] for k in ('STATUS','OVR','RECONF','OPT')] == [1,0,1,0],
          'expected initial RECONF marker')
    for key in fields:
        expected = before[key]
        if key in ('STATUS','OVR'):
            expected = expected.copy()
            expected[slot] ^= 1
        check(expected == after[key], 'unexpected change in '+key)


def replay(records):
    previous = read('references/community/gr-followup.json') + read('references/community/gr-order.json')
    earlier = read('references/community/extra-pair.json')
    paired = read('references/community/c-paired.json')
    history = read('experiments/gr-history.json')['snapshot']['gr']
    check(len(records) == 13 and len(previous) == 7, 'unexpected report count')
    a0, a1, c0, c1, c_repeat, local = records[7:]
    for s, old in zip(records[:7], previous):
        check(all(s[k] == v for k,v in old.items() if k not in ('diagnostic', 'gr_comment_lines')),
              'earlier GR record differs')
    files = [f for f in paired['files'] if '_ssdiag_' in f['role']]
    check(len(earlier['files']) == 2 and len(files) == 3, 'paired file count')
    for s,f,phase in zip(records[7:12], earlier['files']+files, ('pre','post','pre','post','post')):
        check(f['role'].startswith(phase+'_ssdiag_') and s['source'] == f.get('comment',paired['source'])
              and s['attachment'] == f['url'] and
              s['stat_gpc'] == f['raw']['STAT_GPC'] and s['status'] == f['raw']['STATUS'] and
              sum(s['printed_tpc_counts']) == f['gr_unit_tpc'], 'paired fields differ')
    check(local['source'] == 'experiments/gr-history.json' and
          all(local[k] == history[k] for k in ('stat_gpc','status','units_words','printed_tpc_counts')),
          'local GR history differs')
    check(len({fingerprint(s) for s in records}) == 12 and fingerprint(c1) == fingerprint(c_repeat),
          'expected one repeated post topology')
    results = [inspect(s) for s in records]
    check(all(r['dense'] for r in results), 'counterexample to dense pattern')
    check(all(s['map_nonzero'] == 0 and s['map_unreadable'] == (5 if s['arch']=='GA102' else 0)
              for s in records), 'map reports differ')
    def signature(s):
        return tuple(s[k] for k in ('gr_topo_hex','units_words','id_words','map_nonzero','map_unreadable'))
    check(signature(a0) == signature(c0) == signature(local) and
          signature(a1) == signature(c1) == signature(c_repeat), 'GR signature collision differs')
    outcomes = dict(A=transition(a0,a1), C=transition(c0,c1))
    check(outcomes['C'] == transition(c0,c_repeat), 'second post differs')
    for name, slot in [('A',8),('C',6)]:
        t = outcomes[name]
        check((t['row'],t['slot'],t['stable_targets']) == (2,slot,[slot]), 'unexpected location')
        inputs = earlier['files'] if name == 'A' else files
        for post in inputs[1:]:
            check_planes(inputs[0]['raw'], post['raw'], slot)
    return dict(rows=sum(r['rows'] for r in results),
                outside=sum(len(r['lanes'][0]['outside']) for r in results),
                wrong_count=sum(len(r['lanes'][0]['wrong_count']) for r in results),
                transitions=outcomes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--extract', type=Path)
    mode.add_argument('--check', action='store_true')
    args = parser.parse_args()
    if args.extract:
        with args.extract.open('rb') as stream:
            sample = extract_ids(stream.read(2_500_001))
        print(json.dumps(dict(sample=sample, comparison=inspect(sample)), indent=2))
        return
    result = replay(read('references/community/gr-ids.json'))
    print('GR MYINDEX/GPCID replay', result)


if __name__ == '__main__':
    main()
