"""Replay the four pinned GH100 0.9.7 sections, without accessing a device."""
import argparse
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import re

if __package__:
    from .gr_order import check, read
else:
    from gr_order import check, read

PIN = '3a2144d24ebd7118f0087cd62a22d58d1f9511b3'
FILES = [
    ('h100-gh100-2330', '2754fc12b57358b0193003960999a43071bcf2d52beb3661c4385e63ccb8d1f8'),
    ('h200-gh100-2335', 'b1eea826727d3cb9c67a749a1732ce2c13e385f9574fb905d58a82965095d103')]
DATA = 'references/community/gr-gh100.json'
UNREADABLE = 0xbadf5040
STRIDE = 0x10000


def source(folder):
    return ('https://github.com/physicsdolphin/nv-uefi-unlocker/blob/' + PIN +
            '/docs/evidence/' + folder + '/diag-unlock-0.9.7-2x.txt')


def extract(raw, folder):
    """Rebuild from a specific byte-for-byte upstream file. One early and late view per GPU."""
    check(0 < len(raw) < 1_000_000 and sha256(raw).hexdigest() == dict(FILES)[folder],
          'expected the pinned 0.9.7 report')
    lines = raw.decode('utf-8-sig').splitlines()
    def positions(prefix):
        out = [i for i,s in enumerate(lines) if s.strip().startswith(prefix)]
        check(len(out) == 2, 'expected two groups for '+prefix)
        return out
    def numbers(line):
        return [int(v,16) for v in re.findall(r'0x([\da-f]{8})\b',line)]
    def count(line):
        result = re.findall(r'\btpc=(\d+)\b',line)
        check(len(result) == 1, 'printed TPC count')
        return int(result[0])
    samples = []
    last = -1
    for plan, topo, window, table, mask in zip(
            positions('slot0: UNITS'), positions('GR_TOPO_409604'), positions('GR_GPC_WINDOW 0x'),
            positions('GPC    STATUS '), positions('STAT_GPC=')):
        check(last < plan < topo < window < table < mask == table+10, 'crossed GPU sections')
        last = mask
        check('GPC=8 (raw=0x00000008) TPC/GPC=9 (raw=0x00000009)' in lines[topo+1] and
              'GH100 (PMC_BOOT_0=0x180000a1' in lines[table-1], 'geometry')
        check('0x00502608+0x10000*g' in lines[window], 'window type')
        words, status, ids, tpcs = [], [], [], []
        for i in range(8):
            p, w, s = lines[plan+i].strip(), lines[window+i+1].strip(), lines[table+i+1].strip()
            check(p.startswith(f'slot{i}: UNITS') and w.startswith(f'GPC{i}  UNITS') and
                  s.split()[0] == f'GPC{i}', 'incomplete or reordered rows')
            addr, word, red, _, tag_addr, tag = numbers(w)
            paddr, pword, saddr, early, *_ = numbers(p)
            value, opt, ctrl, defective, cp = numbers(s)
            check(addr == paddr == 0x502608 + STRIDE*i and red == addr+12 and tag_addr == addr+16
                  and saddr == 0x820c38 + 4*i, 'printed offsets disagree')
            check(word == pword and count(p) == count(w) and early == value, 'early vs late mismatch')
            check(opt == defective == cp == UNREADABLE and ctrl == 0, 'recheck layer readability')
            words.append(word)
            status.append(value)
            ids.append(tag)
            tpcs.append(count(w))
        reconf = numbers(lines[mask-1])[:8]
        check(reconf == [UNREADABLE]*6 + [0x10301, UNREADABLE], 'unexpected RECONF')
        check('GR_UNIT_TPC sum=66 (readable 8/8 GPCs)  STATUS_OPT_TPC_GPC active=66/72 (MATCH)'
              in lines[window+9], 'incomplete total')
        warnings = re.findall(r'TOPO WARN: GR unit GPC(\d+) TPC_COUNT=(\d+) != STATUS_OPT_TPC_GPC active=(\d+)',
                              '\n'.join(lines[window+10:table]))
        samples.append(dict(plan_lines=[plan+1,plan+8], window_to_mask=[window+1,mask+1],
                            gr_topo=numbers(lines[topo])[1], stat_gpc=numbers(lines[mask])[0],
                            status=status, units=words, ids=ids, tpc=tpcs,
                            warnings=[list(map(int,w)) for w in warnings]))
    return dict(source=source(folder), sha256=dict(FILES)[folder], sections=samples)


def analyze(s):
    check(type(s['stat_gpc']) is int and s['stat_gpc'] == 0 and
          type(s['gr_topo']) is int and s['gr_topo'] in (0x140a0008, 0x180c0008), 'expected all eight groups')
    for name, top in [('status',512), ('units',1<<31), ('ids',1<<31), ('tpc',10)]:
        check(len(s[name]) == 8 and all(type(v) is int and 0 <= v < top for v in s[name]), 'invalid '+name)
    counts = tuple(9 - v.bit_count() for v in s['status'])
    gr = tuple(v & 31 for v in s['units'])
    check(list(gr) == s['tpc'] and min(gr) > 0 and sum(gr) == sum(counts) == 66, 'GR counts')
    diff = [[i,a,b] for i,(a,b) in enumerate(zip(gr,counts)) if a != b]
    check(diff == s['warnings'], 'different warnings')
    residual = tuple(v ^ (i*0x101) for i,v in enumerate(s['ids']))
    check(set(residual) <= {0, 0x2000}, 'new ID residual')
    return dict(status=counts, gr=gr, ascending=tuple(sorted(counts)) == gr,
                residual_rows=tuple(i for i,v in enumerate(residual) if v))


def compatible_orders(records):
    """Possible fixed mappings from GR rows to STATUS slots, conditional on count matching."""
    check(records and all(len(r['gr']) == len(r['status']) == 8 for r in records), 'expected eight rows')
    return [p for p in permutations(range(8))
            if all(tuple(r['status'][slot] for slot in p) == r['gr'] for r in records)]


def replay(data):
    check([(x['source'],x['sha256']) for x in data] == [(source(f),h) for f,h in FILES] and
          all(len(x['sections']) == 2 for x in data), 'wrong reports')
    sections = [s for x in data for s in x['sections']]
    rows = [analyze(s) for s in sections]
    check([(s['plan_lines'],s['window_to_mask']) for s in sections] == [
        ([185,192],[646,677]), ([772,779],[1233,1265]),
        ([160,167],[621,653]), ([748,755],[1209,1241])], 'source ranges')
    check([s['gr_topo'] for s in sections] == [0x140a0008]*2 + [0x180c0008]*2, 'topology word')
    signatures = [(s['status'],s['units'],s['ids']) for s in sections]
    check(signatures[2] == signatures[3] and signatures[1][1:] == signatures[2][1:] and
          [(i,a,b) for i,(a,b) in enumerate(zip(signatures[1][0],signatures[2][0])) if a!=b]
          == [(4,128,64)], 'record distinction')
    check(rows[1:] == [rows[1]]*3 and rows[0]['ascending'] and not rows[1]['ascending'],
          'count profiles')
    check([rows[0]['residual_rows'],rows[1]['residual_rows']] == [(2,3,4,5),(2,3,4,7)], 'ID difference')
    joint = compatible_orders(rows[:2])
    check(joint, 'no compatible order')
    cost = lambda p: sum(i != slot for i,slot in enumerate(p))
    minimum = min(map(cost,joint))
    choices = [sorted({p[i] for p in joint}) for i in range(8)]
    return dict(sections=len(rows), raw_profiles=len({tuple(s['status']) for s in sections}),
                count_profiles=len({(r['status'],r['gr']) for r in rows}),
                ascending=[r['ascending'] for r in rows],
                options=[len(compatible_orders([r])) for r in rows[:2]], shared=len(joint),
                possible_slots=choices, fewest_changes=minimum,
                closest_orders=[list(p) for p in joint if cost(p) == minimum])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--check', action='store_true')
    group.add_argument('--verify-files', type=Path, nargs=2, metavar=('H100','H200'))
    args = parser.parse_args()
    saved = read(DATA)
    if args.verify_files:
        for path, (folder,_), report in zip(args.verify_files, FILES, saved):
            with path.open('rb') as f:
                check(extract(f.read(1_000_000),folder) == report, 'published numbers differ')
    result = replay(saved)
    check(result['options'] == [144,1440] and result['shared'] == 48 and
          result['closest_orders'] == [[0,1,2,3,4,7,6,5]], 'unexpected mapping model')
    print('GH100 replay', result)


if __name__ == '__main__':
    main()
