"""Offline CTA index tests on archived AD102 launches. Never starts a kernel."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

if __package__:
    from . import replay_affinity, replay_bound, replay_clocks, replay_green
else:
    import replay_affinity, replay_bound, replay_clocks, replay_green

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'experiments'
FORECAST = DATA / 'cta-forecast.json'
RESULTS = DATA / 'cta-order.json'
PIN = '09c0310c11f2a6d910fa0e4acdf627cc35c9b252579020c580c451773a00d167'
RESULT_PIN = 'd03632499410c5cab198ab0a8bfbc3aaf852756d9e3a128ef16e0254aabc6fe2'
TRANSFER_PIN = 'f3446b742f3325e86c41409c0cdf9af093fa016b9c7170a1c0d38c6ecd0e32d5'
ALL = tuple(range(33))
require = replay_green.require


def read(name):
    return json.loads((DATA / (name + '.json')).read_bytes())


def digest(seq):
    return hashlib.sha256(bytes(seq)).hexdigest()


def cycle(qs, width=3):
    """q labels sorted numerically, even SMs first, then odd."""
    require(qs and list(qs) == sorted(set(qs)) and
            all(type(q) is int and 0 <= q < 128 for q in qs), 'invalid eligible pairs')
    require(type(width) is int and width > 0, 'invalid batch size')
    return bytes(2*q + p for p in range(2) for q in qs for _ in range(width))


def balanced(qs, size):
    """Exploratory fit. At each step, choose a least-used SM with a fixed tie order."""
    order = cycle(qs, 1)
    require(type(size) is int and size >= 0, 'invalid grid size')
    load = dict.fromkeys(order, 0)
    out = bytearray()
    counts = Counter()
    while len(out) < size:
        left = size - len(out)
        k = 3 if left > 3*len(order) else 2 if left > 2*len(order) else 1
        sm = min(order, key=load.get)
        load[sm] += k
        counts[k] += 1
        out.extend([sm]*k)
    return bytes(out), [counts[i] for i in (3, 2, 1)]


def score(stream, qs):
    """All counts are mismatches. Prefix counts the positions before the first miss."""
    pattern = cycle(qs)
    period = len(pattern)
    n = len(stream)
    require(n >= period and set(stream) == set(pattern), 'incomplete or out-of-mask coverage')
    controls = (bytes(sorted(set(pattern))), cycle(qs, 1))

    def errors(seq):
        return [i for i, s in enumerate(stream) if s != seq[i % len(seq)]]

    misses = errors(pattern)
    prefix = misses[0] if misses else n
    bins = [0]*((n+period-1)//period)
    for i in misses:
        bins[i//period] += 1
    alt, _ = balanced(qs, n)
    return dict(size=n, prefix=prefix, prefix_sha256=digest(stream[:prefix]),
                stream_sha256=digest(stream), first_observed=stream[prefix] if misses else None,
                errors_by_period=bins, balanced_errors=len(errors(alt)),
                control_errors=[[sum(i < period for i in e), len(e)] for e in map(errors, controls)])


def anchors(data):
    replay_clocks.replay(data)
    require([(p['blocks'], p['steps'], len(p['runs'])) for p in data['profiles']] ==
            [(4096, 2048, 12), (1536, 4096, 12)], 'clock profiles')
    for profile in data['profiles']:
        for rows in profile['runs']:
            require([(r[0], r[1]) for r in rows] ==
                    [(s, 3*(s//2) + 99*(s%2)) for s in range(66)], 'anchor mismatch')


def partner_lags(stream, pairs):
    """Circular shifts pairing distinct SMs with the same prior CUPTI label."""
    label = {s: b for b, sms in pairs.items() for s in sms}
    require(all(len(sms) == 2 for sms in pairs.values()) and len(label) == 2*len(pairs)
            and set(stream) == set(label), 'incomplete pair table')
    n = len(stream)
    return [d for d in range(1, n) if all(x != y and label[x] == label[y]
            for x, y in zip(stream, stream[d:] + stream[:d]))]


def check_pairing(stream, pairs):
    require(partner_lags(stream[:198], pairs) == [99], 'ambiguous partner lag')
    membership = {frozenset(pair): b for b, pair in pairs.items()}
    # Use neither of the two retained rows in each pair.
    order = [membership[frozenset((stream[i], stream[i+99]))] for i in range(1, 99, 3)]
    require(len(set(order)) == 33 and sum(i != b for i, b in enumerate(order)) == 32,
            'unexpected logical order')
    return order


def local_clocks(profiles):
    """Recheck the archived binary and the old projection before reading omitted CTAs."""
    out = {}
    for profile in profiles:
        n = profile['blocks']
        sources = [p for p in (ROOT/'dumps').glob('clocks-*/meta.json')
                   if json.loads(p.read_bytes()).get('ptx_sha256') == profile['ptx_sha256']]
        folder = next((p.parent for p in sources if replay_clocks.capture(p.parent) == profile), None)
        require(folder is not None, 'matching local archive required')
        raw = (folder/'timing.bin').read_bytes()
        meta = json.loads((folder/'meta.json').read_bytes())
        require(digest(raw) == meta['timing_sha256'] and len(raw) == 48*n*len(profile['runs']),
                'timing buffer')
        ids = bytearray()
        for i, (idx, _, s0, s1) in enumerate(struct.iter_unpack('<32xIIII', raw)):
            require(idx == i % n and s0 == s1 and s0 in range(66), 'SM endpoints or block index')
            ids.append(s0)
        out[str(n)] = [score(ids[i:i+n], ALL) for i in range(0, len(ids), n)]
    return out


def validate_clock(row, size):
    """Publicly reproducible prefix and aggregate checks. Tails need the original capture."""
    pattern = cycle(ALL)
    n = row['size']
    k = row['prefix']
    bins = row['errors_by_period']
    require(n == size and type(k) is int and len(pattern) <= k < n, 'clock prefix')
    require(len(bins) == (n+197)//198 and all(type(v) is int and
            0 <= v <= max(0, min(n, j+198)-max(k, j))
            for v, j in zip(bins, range(0, n, 198))) and bins[k//198] > 0, 'error bins')
    expected = (pattern * len(bins))[:k]
    first = row['first_observed']
    require(digest(expected) == row['prefix_sha256'] and type(first) is int and
            0 <= first < 66 and first != pattern[k % 198], 'clock mismatch witness')
    require(len(bytes.fromhex(row['stream_sha256'])) == 32, 'bad stream digest')
    if size == 1536:
        alt, batches = balanced(ALL, size)
        require(batches == [446, 33, 132] and score(alt, ALL) == row, 'replica tail fit')
    else:
        require(k == 1584 and row['balanced_errors'] > 0, 'long run boundary')
        prefix_controls = score(expected, ALL)['control_errors']
        require(len(row['control_errors']) == 2 and all(a == c and d <= b <= d+n-k
                for (a, b), (c, d) in zip(row['control_errors'], prefix_controls)), 'control errors')


def transfers():
    """Reconstruct full-device SM streams and use an earlier independent singleton map."""
    affinity = read('affinity')
    replay_affinity.replay(affinity)
    bound = read('affinity-bound')
    replay_bound.replay(bound)
    rows = bound['run']['observations']
    joins = replay_green.analyze_run('trace', [r for r in rows if 'bound' not in r])
    mapping = replay_green.summarize(read('green-map')['runs'])['rows']
    pairs = {r['logical_tpc']: r['sm_ids'] for r in mapping}
    require(sorted(pairs.values()) == [[2*q, 2*q+1] for q in ALL], 'eligible pair map')
    out = {'lane': [], 'affinity': [], 'bound': []}
    order = check_pairing(cycle(ALL), pairs)
    for run in affinity['runs']:
        stream = bytes.fromhex(run['sm_by_block_hex'])
        require(check_pairing(stream, pairs) == order, 'different pairing order')
        out[run['mode']].append(score(stream, ALL))
    for r in rows:
        if 'bound' in r:
            b = joins['tpc_by_part'][r['bound']]
            q = pairs[b][0]//2
            out['bound'].append(score(r['sm_per_block'], [q]))
    return out


def arithmetic_streams(data, pairs):
    """Decode the prior upper-SM bitmap in block order without needing NumPy."""
    joins = replay_green.analyze_run('trace', data['run']['observations'])
    observed = {}
    for i, r in enumerate(data['groups']):
        b = joins['tpc_by_part'][i]
        sms = pairs[b]
        require(b == r['logical_tpc'] and b not in observed and set(sms) == joins['sm_by_part'][i],
                'arithmetic mapping changed')
        bits = bytes.fromhex(r['upper_sm_bits'])
        require(len(bits) == 32, 'warp bitmap size')
        obs = bytes(sms[(byte >> j) & 1] for byte in bits for j in range(8))
        require([[sm, 32*obs.count(sm)] for sm in sms] == r['hist'], 'CTA histogram')
        observed[b] = obs
    require(set(observed) == set(pairs), 'missing arithmetic row')
    return observed


def arithmetic():
    require(digest((DATA/'cta-transfer.json').read_bytes()) == TRANSFER_PIN, 'transfer forecast')
    pairs = {r['logical_tpc']: r['sm_ids'] for r in replay_green.summarize(read('green-map')['runs'])['rows']}
    streams = []
    result = {}
    for name in read('cta-transfer')['sources']:
        observed = arithmetic_streams(read(name), pairs)
        rows = [score(obs, [pairs[b][0]//2]) for b, obs in observed.items()]
        result[name] = dict(**summarize(rows), pass_6=sum(r['prefix'] >= 6 for r in rows),
                            pass_48=sum(r['prefix'] >= 48 for r in rows),
                            errors_48=sum(sum(r['errors_by_period'][:8]) for r in rows))
        streams.append(observed)
    a, b = streams
    identical = sum(a[t] == b[t] for t in pairs)
    require(all(r['pass_48'] == 33 for r in result.values()) and identical == 0, 'transfer differs')
    return result, identical


def summarize(rows):
    return dict(launches=len(rows), blocks=sum(r['size'] for r in rows),
                first_period_errors=sum(r['errors_by_period'][0] for r in rows),
                prefix_length_counts=sorted([k, v] for k, v in Counter(r['prefix'] for r in rows).items()),
                all_errors=sum(sum(r['errors_by_period']) for r in rows),
                control_errors=[[sum(r['control_errors'][i][j] for r in rows) for j in range(2)]
                                for i in range(2)],
                balanced_errors=sum(r['balanced_errors'] for r in rows))


def build(clock_rows):
    require(set(clock_rows) == {'4096', '1536'}, 'clock grids')
    for name, rows in clock_rows.items():
        require(len(rows) == 12, 'clock launches')
        for row in rows:
            validate_clock(row, int(name))
    combined = {**clock_rows, **transfers()}
    totals = {name: summarize(rows) for name, rows in combined.items()}
    require(all(t['first_period_errors'] == 0 and t['all_errors'] > 0 for t in totals.values()),
            'first period or tail')
    return dict(clock_runs=clock_rows, totals=totals, retained_anchors=24*66,
                unselected_clock_positions=24*(198-66), physical_gpc_numbers=None,
                confirmed_recovery=False)


def replay(local=False, record=False):
    require(digest(FORECAST.read_bytes()) == PIN, 'forecast changed')
    data = read('clock-groups')
    anchors(data)
    if record:
        require(local, 'recording requires archived data')
        result = build(local_clocks(data['profiles']))
        with RESULTS.open('x', encoding='utf-8', newline='\n') as f:
            json.dump(result, f, separators=(',', ':'))
            f.write('\n')
        return result
    require(digest(RESULTS.read_bytes()) == RESULT_PIN, 'changed result projection')
    saved = read('cta-order')
    rows = local_clocks(data['profiles']) if local else saved['clock_runs']
    require(build(rows) == saved, 'CTA replay mismatch')
    return saved


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_mutually_exclusive_group()
    command.add_argument('--check', action='store_true')
    command.add_argument('--record', action='store_true')
    parser.add_argument('--local', action='store_true', help='rescore private timing buffers')
    args = parser.parse_args()
    results = replay(args.local, args.record)
    for name, t in results['totals'].items():
        print(name, t)
    print('Arithmetic transfer and identical streams', arithmetic())
