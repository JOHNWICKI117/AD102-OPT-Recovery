"""Offline-only check against the AD103-275 published single-SM-per-TPC projection."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
from struct import unpack_from

if __package__:
    from .gr_order import ROOT, check, read
    from .scg_order import models, observation, positions
    from .pes_order import grouped
else:
    from gr_order import ROOT, check, read
    from scg_order import models, observation, positions
    from pes_order import grouped

FORECAST = 'experiments/ad103-forecast.json'
PIN = 'c0749857ce98382a5cdfc3b78677202092015ba3bcfd3919541f4bd3646bfa4f'
# Hash of 33 observed (sm, g, k, q, v) rows, one unsigned byte per field, in source order.
PROJECTION = '5a1ffe8fc8c38a9b3e79a1558bf3f004ae9bf2a7669cd4f40bb01d1a91d38c42'
ORDER = 'ad103-sm-order.txt'
WINDOW = 'fuse-820000-824000.bin'


def pinned():
    def digest(path):
        return sha256((ROOT / path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()
    check(digest(FORECAST) == PIN, 'forecast changed')
    f = read(FORECAST)
    for path, value in f['model_sha256'].items():
        check(digest('tools/' + path) == value, 'model changed')
    return f


def sections(text):
    """Separate repeated headers before counting observations."""
    groups = []
    for line in text.splitlines():
        _, sep, data = line.partition('AD103_SM_ORDER: ')
        check(sep, 'unexpected line')
        if data == 'gr=0 numSm=66 numTpc=33':
            groups.append([])
            continue
        m = re.fullmatch(r'sm=(\d+) gpc=(\d+) localTpc=(\d+) globalTpc=(\d+) '
                         r'vgpc=0 migratable=0 ugpu=0 cpc=0 vtpc=(\d+)', data)
        check(groups and m, 'unexpected row or header')
        row = tuple(map(int, m.groups()))
        sm, g, k, q, v = row
        check(q == len(groups[-1]) and sm == 2*q and g < 6 and k < 6 and v < 6, 'row indices')
        groups[-1].append(row)
    check(len(groups) == 2 and len(groups[0]) == 33 and groups[0] == groups[1],
          'incomplete or different sections')
    return groups[0]


def projection(rows):
    return sha256(bytes(x for row in rows for x in row)).hexdigest()


def archived_layers(blob):
    """Selected byte offsets in one 16 KiB archive. See research/ad103-order.md for sources."""
    check(len(blob) == 16384, 'window length')

    def at(*indices):
        return [unpack_from('<I', blob, i)[0] for i in indices]

    def seven(offset):
        return at(*range(offset, offset + 28, 4))

    return dict(STAT_GPC=at(0xc1c)[0], STATUS=seven(0xc38), OPT=seven(0x760),
                CTRL=seven(0x838), OVR=seven(0xa40), RECONF=at(*range(0x788, 0x7a0, 4), 0xb94),
                DEFECTIVE=at(0x5c8, 0x508, 0x50c, 0x514, 0x564, 0x5ac, 0xb84),
                DISABLE_CP=at(0x230, 0x504, 0x5f4, 0x5a0, 0x4c4, 0x4cc, 0xb8c))


def facts(f):
    a = f['known']
    return dict(STAT_GPC=a['gpc_status'], STATUS=a['status'], OPT=a['opt'],
                RECONF=[0, 0, 1, 0, 0, 0, 0], CTRL=[0]*7, OVR=[0]*7,
                DEFECTIVE=[0]*7, DISABLE_CP=[0]*7)


def active(raw, widths):
    """Project enabled rows only, preserving slot numbers and valid bit widths."""
    out = {}
    for g, w in enumerate(widths):
        valid = (1 << w) - 1
        status = raw['STATUS'][g] & valid
        opt = raw['OPT'][g] & valid
        extra = raw['RECONF'][g] & ~raw['OVR'][g] & valid
        check(status == opt | extra, 'layer mismatch')
        if raw['STAT_GPC'] & (1 << g):
            check(status == valid, 'unexpected disabled row')
            continue
        check(not any(raw[k][g] & valid for k in ('CTRL', 'DEFECTIVE', 'DISABLE_CP')),
              'unexpected active-group markers')
        out[g] = (valid ^ status, opt, extra)
    return out


def expand(f, name):
    """Expand the fixed per-group strings without fitting any rotation or permutation."""
    rows = []
    slots = [0]*6
    for q, x in enumerate(f[name]['g_by_q']):
        g = int(x)
        kind = 'short' if f['known']['counts'][g] == 5 else 'full'
        k = int(f[name]['k_' + kind][slots[g]])
        slots[g] += 1
        rows.append((2*q, g, k, q, int(f['v_by_k_' + kind][k])))
    check(slots == f['known']['counts'], 'group lengths')
    return rows


def verify(directory, f):
    def capture(name, n, key):
        with (directory / name).open('rb') as stream:
            data = stream.read(n+1)
        check(len(data) == n and sha256(data).hexdigest() == f[key], 'wrong archived input')
        return data
    rows = sections(capture(ORDER, 9726, 'order_sha256').decode('ascii'))
    check(archived_layers(capture(WINDOW, 16384, 'mask_sha256')) == facts(f), 'archived fields')
    return rows


def replay(directory=None):
    f = pinned()
    source = active(facts(f), f['assumed_widths'])
    check(list(source) == [0, 1, 2, 4, 5, 6], 'AD103 slots')
    for name in ('local-history', 'screenshot'):
        local = read('experiments/' + name + '.json')['blocks'][0]['raw']
        other = active(local, [6]*12)
        check(list(source) != list(other) and sorted(source.values()) == sorted(other.values()),
              'active layer multisets differ')
    masks = f['active_by_logical_group']
    check(sorted(x[0] for x in source.values()) == masks, 'active counts')
    prediction = expand(f, 'first_rotate_longest_virtual')
    rows = prediction if directory is None else verify(directory, f)
    check(projection(rows) == PROJECTION, 'representative projection')
    check(rows == prediction, 'projected rows changed')
    pairs = [[g, k] for s, g, k, q, v in rows]
    check(pairs == observation(), 'local proxy differs')
    variants = models(masks, f['position_to_pes'])
    check(variants['last'] == [[g, k] for s, g, k, q, v in expand(f, 'last')], 'last control')
    errors = {mode: len(positions(seq, pairs)) for mode, seq in variants.items()}
    check(errors == dict(rotate=0, longest=0, first=0, last=33, virtual=0), 'pair errors')
    check(sum(a != b for (a, _), (b, _) in zip(variants['last'], pairs)) == 24, 'group errors')
    order, ranks = grouped(masks, f['position_to_pes'], 'natural')
    lookup = {tuple(pair): rank for pair, rank in zip(order, ranks)}
    check(all(lookup[g, k] == v for sm, g, k, q, v in rows), 'virtual ranks')
    return errors


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--verify-files', type=Path, help='directory containing both original archives')
    p.add_argument('--check', action='store_true', help='check the published numerical result')
    args = p.parse_args()
    print('Original files' if args.verify_files else 'Projection digest only',
          '| 33 representatives, odd SMs unobserved | mismatches', replay(args.verify_files))
