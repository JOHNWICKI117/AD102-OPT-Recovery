"""Extract topology facts from the three pinned GRFS text reports. No device or network I/O."""
from hashlib import sha1, sha256
import re
from struct import unpack_from

if __package__:
    from .gr_order import check
else:
    from gr_order import check


BASE = 'https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/'
SOURCES = {
    'AD104': ('real_ad104/grfs_probe_real_ad104_4070.txt', '19b6f6027165b7360d6fad555cda5234d0bb6721'),
    'GA104': ('real_ga104/grfs_probe_real_ga104_3060ti.txt', 'de26cdbc4f866cc3486e8b6a309e67a52ad28a92'),
    'TU116': ('real_tu116/grfs_probe_real_tu116_1660s.txt', 'ab9b1c31d11a2af9fe011eca0831a3aa1b4d7c76'),
}


def response(line, size):
    m = re.fullmatch(r'CTRL cmd=0x[\da-f]+ status=0x00000000 size=(\d+) in=[\da-f]+ out=([\da-f]+)',line)
    check(m and int(m[1]) == size and len(m[2]) == size*2, 'missing or failed output')
    return bytes.fromhex(m[2])


def queries(lines, start, n):
    """Verify the text projection against the archived little-endian 580 response."""
    check(lines[start].endswith(' st=0'), 'failed batch')
    buf = response(lines[start-1], 1928)
    check(unpack_from('<H',buf)[0] == n <= 96, 'query count')
    stride = (len(buf)-8)//96
    items = []
    for i in range(n):
        row = re.fullmatch(r'\s*q(\d+)\s+type=(\d+)\s+status=(\w+)\s+d0=(\w+) d1=(\w+)', lines[start+i+1])
        check(row and int(row[1]) == i, 'query index')
        fields = tuple(int(x,0) for x in row.groups()[1:])
        check(fields == unpack_from('<H2xIII', buf, 8+i*stride), 'query fields disagree')
        items.append(fields)
    return items


def projection(batch, n):
    check(len(batch) == 49 and batch[0] == (1,0,n,0), 'logical count')
    valid = []
    for kind, start in ((2,1),(3,17)):
        values = []
        for g, (query, status, index, value) in enumerate(batch[start:start+16]):
            check((query,index) == (kind,g), 'unexpected query type or index')
            if g < n:
                check(status == 0, 'failed active entry')
                values.append(value)
            else:
                check(status != 0, 'unexpected successful entry')
        valid.append(values)
    return valid


def sm_pairs(lines, start, counts):
    buf = response(lines[start-1], 9240)
    ns, nt = unpack_from('<HH',buf,512*18)
    check(0 < nt == sum(counts) and ns == 2*nt <= 512 and
          lines[start] == f'GR_GET_GLOBAL_SM_ORDER st=0 numSm={ns} numTpc={nt}', 'SM totals')
    pairs = []
    for i in range(ns):
        fields = unpack_from('<9H',buf,i*18)
        named = lines[start+1+i].split()
        check(named[0] == 'sm'+str(i) and tuple(map(int,named[1:])) == fields, 'SM fields disagree')
        g,t,lane,global_t,vg,*_ = fields
        check(vg == 0 and global_t == i//2 and lane == i%2, 'unexpected SM ordering or virtual GPC')
        check(g < len(counts) and t < counts[g], 'SM coordinate')
        if lane == 0:
            pairs.append([g,t])
        else:
            check(pairs[-1] == [g,t], 'split SM pair')
    check(len({tuple(p) for p in pairs}) == nt, 'duplicated pair')
    return pairs


def extract(raw, die):
    path, oid = SOURCES[die]
    check(0 < len(raw) <= 200000 and sha1(b'blob %d\0'%len(raw)+raw).hexdigest() == oid,
          'expected the pinned Git blob')
    lines = raw.decode('utf8').splitlines()

    def find(prefix):
        result = [i for i,line in enumerate(lines) if line.startswith(prefix)]
        check(len(result) == 1, 'missing or repeated '+prefix)
        return result[0]

    def capture(pattern):
        return [tuple(int(x,0) for x in m.groups()) for line in lines if (m := re.fullmatch(pattern,line))]

    find('GRFS_PROBE driver=580.159.04 ')
    find('GRFS_PROBE_DONE')
    ((group_mask,),) = capture(r'GR_GET_GPC_MASK st=0 gpcMask=(\w+) contiguous=\d+')
    n = group_mask.bit_count()
    check(0 < n <= 16, 'group count')
    short = find('GRMGR map batch')
    long = find('GRMGR exploratory batch (GPC_COUNT,')
    sm = find('GR_GET_GLOBAL_SM_ORDER ')
    chiplets, masks = projection(queries(lines,long,49), n)
    check(queries(lines,short,n) == [(2,0,g,p) for g,p in enumerate(chiplets)], 'two maps differ')
    physical = capture(r'phys gpc (\d+): TPC_MASK st=0 (\w+)')
    logical = capture(r'logical gpc (\d+): NUM_TPCS st=0 (\d+)')
    check([g for g,_ in logical] == list(range(n)) and
          [p for p,_ in physical] == [p for p in range(16) if group_mask >> p & 1], 'missing groups')
    counts = [v for _,v in logical]
    check(capture(r'GR_GET_GFX_GPC_AND_TPC_INFO st=0 physGfxGpcMask=(\w+) numGfxTpc=(\d+)')
          == [(group_mask,sum(counts))], 'GFX data differ')
    indexed = capture(r'index\s+(\d+): TPC_MASK st=(\w+) (\w+) \| NUM_TPCS st=(\w+) (\d+) \| .*')
    check([s[0] for s in indexed] == list(range(16)), 'index coverage')
    for i,mask_status,mask,count_status,total in indexed:
        check(mask_status == 0 and mask == dict(physical).get(i,0), 'physical mask disagreement')
        check((count_status == 0 and total == counts[i]) if i < n else count_status != 0,
              'logical count disagreement')
    ((status,value),) = capture(r'GR_GET_PHYS_GPC_MASK st=(\w+) physGpcMask=(\w+)(?: \(PRIVILEGED\))?')
    check(status or value == group_mask, 'optional physical mask differs')
    return dict(arch=die, source=BASE+path, sha256=sha256(raw).hexdigest(),
                lines=dict(map=short+1, sm_table=sm+1, batch=long+1),
                gpc_mask=group_mask, physical_tpc=[list(s) for s in physical],
                optional_mask_status=status, optional_mask=None if status else value,
                chiplets=chiplets, logical_counts=counts, tpc_masks=masks,
                pair_coordinates=sm_pairs(lines,sm,counts))
