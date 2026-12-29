"""Read only the selected numerical fields in six existing, pinned reports."""
from hashlib import sha256
import re
from struct import unpack_from

if __package__:
    from .tpc_rank_check import BASE, SOURCES, PINS, extract, boot, read, check, TEXT, BOOTS
else:
    from tpc_rank_check import BASE, SOURCES, PINS, extract, boot, read, check, TEXT, BOOTS


GA106 = 'experiments/ga106-predictions.json'
EVIDENCE = 'references/community/pes-order.json'


def fields_580(table):
    """580.159.04 internal layout. One populated engine in this file."""
    check(len(table) == 8*4324 and all(unpack_from('<HH',table,i*4324+4320) == (0,0)
                                      for i in range(1,8)), 'extra engine or table length')
    ns,nt = unpack_from('<HH',table,4320)
    check((ns,nt) == (28,14), 'unexpected GA106 counts')
    pairs, virtual = [], []
    for i in range(ns):
        g,k,lane,q,vg,_,_,_,v = unpack_from('<9H',table,18*i)
        check((lane,q,vg) == (i%2,i//2,0), 'row numbering differs')
        if lane == 0:
            pairs.append([g,k])
            virtual.append(v)
        else:
            check([g,k] == pairs[-1] and v == virtual[-1], 'split pair')
    check(len(set(map(tuple,pairs))) == nt, 'reused SM pair')
    return pairs, virtual


def read_ga106(raw):
    f = read(GA106)
    check(len(raw) == 1229472 and sha256(raw).hexdigest() == f['source_sha256'], 'wrong GA106 source')
    def duplicate(i,j,n):
        a,b = raw[i:i+n], raw[j:j+n]
        check(len(a) == n and a == b, 'inconsistent repeated table')
        return a
    m = duplicate(156792,568376,3008)
    s = duplicate(194728,606312,34592)
    check(unpack_from('<I',m,0)[0] == f['gpc_mask'] == unpack_from('<I',m,132)[0], 'GPC mismatch')
    check(list(unpack_from('<16I',m,4)) == f['by_slot']+[0]*13, 'physical masks differ')
    check(list(unpack_from('<16I',m,68)) == f['logical_counts']+[0]*13, 'logical counts differ')
    pairs,virtual = fields_580(s)
    return dict(arch='GA106', source=BASE+f['file'], pair_coordinates=pairs,
                tpc_to_pes=list(unpack_from('<5I',m,200)), virtual=virtual,
                mask_table_sha256=sha256(m).hexdigest(), sm_table_sha256=sha256(s).hexdigest())


def earlier(raw, record):
    arch = record['arch']
    width = max(record['logical_counts'])
    if arch in PINS:
        check(boot(raw,arch) == record, 'wrong 575 record')
        table = PINS[arch][3][0]
        # The 575 internal structure uses 12 GPC entries and seven fields per SM.
        assignment = list(unpack_from(f'<{width}I',raw,table+152))
        virtual = None
    else:
        check(extract(raw,arch) == record, 'wrong 580 record')
        lines = raw.decode('utf8').splitlines()
        matches = [re.fullmatch(r'logical gpc (\d+): PES_INFO st=0 .* t2p=([\d,]+)',line) for line in lines]
        rows = [(int(m[1]),list(map(int,m[2].split(',')))[:width]) for m in matches if m]
        check([g for g,v in rows] == list(range(len(record['chiplets']))) and
              len({tuple(v) for g,v in rows}) == 1, 'incomplete or varying t2p')
        assignment = rows[0][1]
        # extract() has already checked every column against the nine-field binary projection.
        start = record['lines']['sm_table']
        values = [int(lines[start+i].split()[-1]) for i in range(2*len(record['pair_coordinates']))]
        check(values[::2] == values[1::2], 'unequal virtual TPC within pair')
        virtual = values[::2]
    return dict(arch=arch,tpc_to_pes=assignment,virtual=virtual)


def verify(directory):
    saved = read(EVIDENCE)
    def capture(url):
        with (directory/url.split('/')[-1]).open('rb') as stream:
            return stream.read(1_300_000)
    fresh = [earlier(capture(r['source']),r) for r in read(TEXT)+read(BOOTS)]
    fresh.append(read_ga106(capture(BASE+read(GA106)['file'])))
    check(fresh == saved, 'PES projection mismatch')
