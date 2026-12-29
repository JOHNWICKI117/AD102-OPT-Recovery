"""Offline identifiability bounds for the published A/C 33-to-34 profiles.

An anchor follows one independently identified surviving TPC from old q to new q.
Equal software labels alone never supply such an identity. Each old group stays
together and one short group gains a member. The two stages may relabel groups.
No observations are collected here.
"""
import argparse
from collections import Counter, defaultdict
from itertools import combinations, permutations, product


# Index groups by their first q in each cycle, i.e. q % 6, rather than by
# logical GPC. The short rows come last in this representation.
OLD = (6, 6, 6, 5, 5, 5)
NEW = (6, 6, 6, 6, 5, 5)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def worlds():
    """Return old-to-new q vectors keyed by no physical slot names.

    Under the bit-zero ordering model the growing row gains its first visit.
    Every survivor in that row moves one round later. Other rows keep rank.
    """
    result = {}
    for dest in permutations(range(6)):
        gain = tuple(NEW[d] - OLD[i] for i, d in enumerate(dest))
        if sorted(gain) != [0, 0, 0, 0, 0, 1]:
            continue
        added = dest[gain.index(1)]
        vector = tuple(6 * (q // 6 + gain[q % 6]) + dest[q % 6]
                       for q in range(sum(OLD)))
        check(sorted((*vector, added)) == list(range(sum(NEW))), 'post coverage')
        result[vector] = added
    return result


def candidates(models, anchors):
    """Compatible new q values. An empty set rejects all ordered worlds."""
    check(all(type(q) is int and 0 <= q < sum(OLD) and
              type(p) is int and 0 <= p < sum(NEW)
              for q, p in anchors.items()), 'invalid anchor')
    return {added for vector, added in models.items()
            if all(vector[q] == p for q, p in anchors.items())}


def worst_cases(models):
    """For each set of old row offsets, maximize ambiguity over outcomes.

    A single survivor in a row reveals that row's destination. Every other
    member has exactly the same shift, so further anchors add no information.
    """
    bounds = {}
    for n in range(7):
        for rows in combinations(range(6), n):
            outcomes = defaultdict(set)
            for vector, added in models.items():
                outcomes[tuple(vector[i] for i in rows)].add(added)
            bounds[rows] = max(map(len, outcomes.values()))
    return bounds


def unordered():
    """Abandon rank assumptions, keeping observable group membership.

    One query follows one chosen old member into its new group and position.
    The growing group has five survivors and one unknown insertion. With no
    prior target label, any of the three old short groups could grow.
    """
    positions = range(max(NEW))
    size, groups = min(OLD), OLD.count(min(OLD))
    # The last entry represents the insertion. Any k distinct survivor
    # observations can be renamed to the first k positions by symmetry.
    remaining = tuple(len({order[-1] for order in permutations(positions)
                           if order[:k] == tuple(range(k))})
                      for k in range(size + 1))
    known = remaining.index(1)
    # Probing an untouched short group either finds the target or eliminates
    # one group. A repeat in a rejected row or a probe in an old full row
    # cannot resolve any remaining within-target permutation.
    adaptive = known
    for _ in range(1, groups):
        adaptive = max(known, 1 + adaptive)
    fixed = min(sum(plan) for plan in product(range(size + 1), repeat=groups)
                if all(remaining[k] == 1 for k in plan))
    return dict(remaining=remaining, known=known, adaptive=adaptive, fixed=fixed)


def replay():
    models = worlds()
    check(Counter(models.values()) == {q: 36 for q in range(4)}, 'ordered worlds')
    bounds = worst_cases(models)
    guaranteed = tuple(sum(len(rows) == n and w == 1 for rows, w in bounds.items())
                       for n in range(7))
    check(len(bounds) == 64 and guaranteed == (0, 0, 0, 2, 6, 6, 1), 'row subsets')
    largest = max(sum(OLD[i] for i in rows) for rows, w in bounds.items() if w > 1)
    witness = {q: q + 1 for q in range(sum(OLD)) if q % 6 in (0, 1, 3, 4)}
    choices = sorted(candidates(models, witness))
    check(largest == len(witness) == 22 and choices == [0, 3], 'ambiguous witness')
    free = unordered()
    check(free == dict(remaining=(6, 5, 4, 3, 2, 1), known=5, adaptive=7, fixed=15),
          'unordered bounds')
    return dict(worlds=len(models), subsets=len(bounds), guaranteed_by_size=guaranteed,
                max_ambiguous=largest, arbitrary_sufficient=largest + 1,
                witness_choices=choices, unordered=free)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.parse_args()
    print('Conditional bounds only', replay())
