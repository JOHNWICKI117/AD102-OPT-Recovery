"""Fit an empirical permutation on projected CUDA rows, then compare a held-out field."""

import argparse
import json
from itertools import groupby, product
from pathlib import Path

EXPERIMENTS = Path(__file__).resolve().parents[1] / "experiments"
SEGMENTS = 6
MAX_LENGTH = 6


def pair_order(rows):
    """Require a bijection on dense logical labels and even-aligned SM pairs."""
    if not isinstance(rows, list) or not SEGMENTS <= len(rows) <= SEGMENTS * MAX_LENGTH:
        raise ValueError("row count incompatible with the segment model")
    n = len(rows)
    order = [None] * n
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid row")
        bit, ids = row.get("logical_tpc"), row.get("sm_ids")
        if type(bit) is not int or not 0 <= bit < n or order[bit] is not None:
            raise ValueError("expected one row per logical label 0..n-1")
        if not isinstance(ids, list) or len(ids) != 2 or any(type(i) is not int for i in ids):
            raise ValueError("expected two integer SM labels")
        low, high = sorted(ids)
        if low % 2 or high != low + 1:
            raise ValueError("expected an even-aligned adjacent SM pair")
        order[bit] = low // 2
    if sorted(order) != list(range(n)):
        raise ValueError("expected one pair per quotient 0..n-1")
    return order


def runs(order, modulus):
    """Infer maximal contiguous runs without imposing segment boundaries."""
    return [(residue, len(list(entries)))
            for residue, entries in groupby(q % modulus for q in order)]


def index_vector(lengths):
    return [g for g, size in enumerate(lengths) for _ in range(size)]


def formula(lengths, modulus, shift, phase):
    return [modulus * k + g % modulus
            + shift * ((k % 2) ^ int(g < SEGMENTS // 2) ^ phase)
            for g, size in enumerate(lengths) for k in range(size)]


def errors(actual, predicted):
    return sum(a != p for a, p in zip(actual, predicted, strict=True))


def fit(rows):
    order = pair_order(rows)
    n = len(order)
    vectors = {v: index_vector(v) for v in product(range(1, MAX_LENGTH + 1), repeat=SEGMENTS)
               if sum(v) == n}
    sensitivity = []
    candidates = []
    for m in range(1, n + 1):
        boundaries = runs(order, m)
        lengths = tuple(length for _, length in boundaries)
        residues = [q % m for q in order]
        scores = {v: errors(residues, (g % m for g in groups))
                  for v, groups in vectors.items()}
        # A constant modular translation must equal the first observation since g starts at 0.
        offset = residues[0]
        translated_matches = (sum(all((g + offset) % m == r
                                      for g, r in zip(groups, residues, strict=True))
                                  for groups in vectors.values()) if offset else
                              sum(score == 0 for score in scores.values()))
        sensitivity.append({
            "modulus": m, "maximal_runs": len(boundaries),
            "min_residue_mismatches": min(scores.values()),
            "exact_vectors": sum(score == 0 for score in scores.values()),
            "start_residue": offset, "exact_vectors_free_start": translated_matches,
            "six_run_lengths": list(lengths) if len(lengths) == SEGMENTS else None,
        })
        if m == 1 or scores.get(lengths) != 0:
            continue
        # Search both phases and all positive shifts below the number of pairs.
        trials = [(errors(order, formula(lengths, m, shift, phase)), shift, phase)
                  for shift in range(1, n) for phase in (0, 1)]
        best = min(trials)[0]
        candidates.append({
            "modulus": m, "lengths": list(lengths),
            "residues": [r for r, _ in boundaries],
            "tested_formulas": len(trials), "min_pair_mismatches": best,
            "best_parameters": [{"shift": d, "phase": s}
                                for score, d, s in trials if score == best],
        })
    return {
        "pair_order_by_logical_tpc": order,
        "identity_mismatches": errors(order, range(n)),
        "segment_count": SEGMENTS, "max_segment_length": MAX_LENGTH,
        "length_vectors_tested_per_modulus": len(vectors),
        "modulus_scan": sensitivity, "run_candidates": candidates,
    }


def report(directory):
    rows = json.loads((directory / "green-map.json").read_bytes())["summary"]["rows"]
    fitted = fit(rows)
    # Read the comparator only after the model has been fixed.
    decoded = json.loads((directory / "gr-history.json").read_bytes())["decoded_tpc"]
    if (not isinstance(decoded, list) or len(decoded) != SEGMENTS
            or any(type(v) is not int or not 1 <= v <= MAX_LENGTH for v in decoded)):
        raise ValueError("invalid decoded_tpc comparator")
    return {
        "fit": fitted,
        "same_board_comparison": {
            "decoded_tpc": decoded,
            "matching_moduli": [c["modulus"] for c in fitted["run_candidates"]
                                if c["lengths"] == decoded],
        },
        "scope": "Post hoc, single board. No physical mapping. Blind replication pending.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail on missing or stale results")
    args = parser.parse_args()
    output = EXPERIMENTS / "logical-order.json"
    data = json.dumps(report(EXPERIMENTS), indent=2) + "\n"
    if args.check:
        if not output.is_file() or output.read_text(encoding="utf-8") != data:
            raise SystemExit("logical-order.json missing or stale")
        print("logical-order.json verified")
    else:
        output.write_bytes(data.encode("utf-8"))
        print("logical-order.json generated")


if __name__ == "__main__":
    main()
