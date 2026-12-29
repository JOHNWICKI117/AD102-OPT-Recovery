"""Score fixed GPC partition forecasts against two Hopper software measurements."""
import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from itertools import combinations, permutations, product
from pathlib import Path

if __package__:
    from .gr_order import ROOT, check, read
    from .hopper_tables import verify
    from .pes_order import weave
    from .scg_order import partition, score
else:
    from gr_order import ROOT, check, read
    from hopper_tables import verify
    from pes_order import weave
    from scg_order import partition, score

FORECAST = 'experiments/hopper-forecast.json'
OBSERVED = 'references/community/hopper-membership.json'
PIN = '31783ae85472eb0574a4f15bf908c6011def1250070239aae27d7a317ce29378'


def canonical(labels):
    # One character per position, including the eleven-group AD102 control.
    ranks = partition(labels)
    check(ranks and max(ranks) < 16, 'need 1 to 16 groups')
    return ''.join('0123456789abcdef'[rank] for rank in ranks)


@lru_cache(maxsize=8192)
def best_classes(state, pes):
    """Group identity affects only the final tie. Cache the other three fields."""
    caps, left = zip(*state)
    check(1 <= pes <= min(caps) and any(left), 'PES hypothesis or empty state')
    scores = {}
    for i, key in enumerate(state):
        if left[i] and key not in scores:
            trial = list(left)
            trial[i] -= 1
            # Within the chosen GPC the highest score always preserves a PES
            # if possible. After r members remain, min(r, pes) are represented.
            live = sum(min(n, pes) for n in trial)
            scores[key] = score(caps, trial, live, pes*len(state))
    best = max(scores.values())
    return frozenset(k for k, value in scores.items() if value == best)


def scg_groups(caps, pes):
    out = []
    left = list(caps)
    for _ in range(sum(caps)):
        state = list(zip(caps, left))
        best = best_classes(tuple(sorted(state)), pes)
        pick = next(i for i, key in enumerate(state) if key in best)
        out.append(pick)
        left[pick] -= 1
    return canonical(out)


def digest(streams):
    body = ''.join(s + '\n' for s in sorted(streams))
    return dict(count=len(streams), sorted_lines_sha256=sha256(body.encode('ascii')).hexdigest())


def predictions(case):
    sizes = case['sorted_counts']
    counts = set(permutations(sizes))
    check(len(counts) == case['orders'], 'count permutations')
    out = {name: set() for name in ('longest', 'rotate', 'scg_three', 'scg_uniform_1_to_6')}
    for c in counts:
        streams = [[g]*n for g, n in enumerate(c)]
        for rule in ('longest', 'rotate'):
            out[rule].add(canonical(weave(streams, rule)))
        for p in range(1, 7):
            labels = scg_groups(c, p)
            out['scg_uniform_1_to_6'].add(labels)
            if p == 3:
                out['scg_three'].add(labels)
    for key, streams in out.items():
        if key == 'longest':
            check(streams == {case[key]}, 'longest forecast')
        else:
            check(digest(streams) == case[key], 'forecast set changed: ' + key)
    return out


def same(seq):
    return {(i, j) for i, j in combinations(range(len(seq)), 2) if seq[i] == seq[j]}


def longest_fixed_prefix(seq):
    """Post-hoc diagnostic for any fixed cyclic priority, ignoring unused labels.

    Every represented group must appear on its first turn. First appearance
    therefore fixes the only possible relative priority for each prefix.
    """
    check(0 < len(seq) <= 240, 'sequence size')
    for end in range(len(seq), 0, -1):
        prefix = seq[:end]
        queues = [[g]*n for g, n in Counter(prefix).items()]
        if weave(queues, 'natural') == list(prefix):
            return end
    raise AssertionError('the first position alone must fit')


def primary_failures(seq):
    """Test each observed choice against its own prefix, without choosing any PES model."""
    initial = Counter(seq)
    left = initial.copy()
    errors = []
    for q, chosen in enumerate(seq):
        rates = {g: min(512*(left[h] - (h == g)) // n for h, n in initial.items())
                 for g in initial if left[g]}
        best = max(rates.values())
        if rates[chosen] < best:
            errors.append((q, rates[chosen], best))
        left[chosen] -= 1
    return errors


def tail_check(prefix):
    """Discard the last four assignments. Even permit completions exceeding nine per group."""
    check(len(prefix) == 62 and set(prefix) == set('01234567'), 'prefix')
    completions = Counter()
    for tail in product('01234567', repeat=4):
        sizes = Counter(prefix + ''.join(tail))
        check(sizes[prefix[0]] < max(sizes.values()), 'longest start still possible')
        completions[tuple(sorted(sizes.values()))] += 1
    return completions


def analyze(observed, case):
    check(len(observed) == 66 and observed == canonical(observed)
          and sorted(Counter(observed).values()) == case['sorted_counts'], 'wrong profile')
    expected = predictions(case)
    truth = same(observed)
    diffs = {s: truth ^ same(s) for s in set.union(*expected.values())}
    summary = {}
    for rule, streams in expected.items():
        counts = [len(diffs[s]) for s in streams]
        summary[rule] = (len(streams), min(counts), max(counts))
    return summary, primary_failures(observed), set.intersection(*diffs.values())


def replay(directory=None):
    check(sha256((ROOT / FORECAST).read_bytes().replace(b'\r\n', b'\n')).hexdigest() == PIN,
          'forecast SHA-256')
    f = read(FORECAST)
    data = read(OBSERVED)
    if directory:
        verify(directory, data)
    a, b = (data[k]['membership'] for k in ('H100', 'H200'))
    check([i for i, (x, y) in enumerate(zip(a, b)) if x != y] == [64, 65]
          and len(same(a) ^ same(b)) == 29, 'observations changed')
    completions = tail_check(a[:62])
    result = {}
    witnesses = []
    for gpu, seq in [('H100', a), ('H200', b)]:
        summary, failures, robust = analyze(seq, f[gpu])
        n = completions[tuple(f[gpu]['sorted_counts'])]
        witnesses.append(robust)
        result[gpu] = dict(scores=summary, failures=failures, possible_tails=n,
                           fixed_prefix=longest_fixed_prefix(seq))
    both = set.intersection(*witnesses)
    check((1, 46) in both and a[1] == a[46] and b[1] == b[46], 'missing common witness')
    return result, len(both)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--verify-files', type=Path, help='folder with the two cited PDFs')
    parser.add_argument('--labels', type=int, nargs='+',
                        help='post-hoc check of one group label per position in ascending order')
    args = parser.parse_args()
    if args.labels is not None:
        if min(args.labels) < 0 or len(args.labels) > 240:
            parser.error('expected up to 240 nonnegative labels')
        print('Longest prefix consistent with fixed cyclic priority:',
              longest_fixed_prefix(args.labels), 'of', len(args.labels))
        if not (args.check or args.verify_files):
            raise SystemExit(0)
    result, count = replay(args.verify_files)
    for gpu, r in result.items():
        print(gpu, r)
    print('Pairwise contradictions shared across both profiles and all fixed candidates', count)
    if args.check:
        for gpu, minima, tails in [('H100', [372, 370, 372, 372], 1),
                                   ('H200', [366, 328, 364, 364], 120)]:
            row = result[gpu]
            check([v[1] for v in row['scores'].values()] == minima, 'score changes')
            check(len(row['failures']) == 8 and row['possible_tails'] == tails, 'prefix changes')
            check(row['fixed_prefix'] == 62, 'first reappearance changed')
        check(count == 127, 'shared contradictions')
