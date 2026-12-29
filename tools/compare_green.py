"""Replay and compare two offline CUDA green-context suites. JSON goes to stdout."""

import argparse
import hashlib
import json
from pathlib import Path

if __package__:
    from .replay_green import summarize
else:
    from replay_green import summarize


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def replay(data):
    summary = summarize(data["runs"])
    if canonical(summary) != canonical(data["summary"]):
        raise ValueError("saved summary differs from replay")
    if "suite" in data:
        attribute = data["suite"]["sm_attribute"]
        if type(attribute) is not int or attribute != summary["sm_count"]:
            raise ValueError("suite SM attribute differs from replay")
    return summary


def printable(key):
    return list(key) if isinstance(key, tuple) else key


def coverage(old, new):
    a, b = set(old), set(new)
    return {
        "before_count": len(a), "after_count": len(b), "delta": len(b) - len(a),
        "shared_count": len(a & b),
        "added": [printable(x) for x in sorted(b - a)],
        "removed": [printable(x) for x in sorted(a - b)],
    }


def changes(old, new, key_name):
    return [
        {key_name: printable(key), "before": printable(old[key]), "after": printable(new[key])}
        for key in sorted(old.keys() & new.keys()) if old[key] != new[key]
    ]


def indexes(summary):
    by_tpc = {}
    by_partition = {}
    by_partner = {}
    for row in summary["rows"]:
        tpc, pair = row["logical_tpc"], tuple(sorted(row["sm_ids"]))
        by_tpc[tpc] = pair
        by_partition[row["partition"]] = {"logical_tpc": tpc, "sm_ids": list(pair)}
        a, b = pair
        by_partner[a], by_partner[b] = b, a
    return by_tpc, {pair: t for t, pair in by_tpc.items()}, by_partner, by_partition


def compare(before, after):
    """Always replay both inputs. Equal numeric labels are comparison keys only."""
    a, b = replay(before), replay(after)
    t0, p0, s0, order0 = indexes(a)
    t1, p1, s1, order1 = indexes(b)
    if order0 == order1:
        relation = "same_observed_map"
    elif t0 == t1:
        relation = "partition_order_only"
    elif p0.keys() == p1.keys() and t0.keys() == t1.keys():
        relation = "same_pairs_reassigned_to_logical_labels"
    elif s0.keys() == s1.keys() and t0.keys() == t1.keys():
        relation = "same_labels_different_pairings"
    elif len(s0) == len(s1):
        relation = "equal_counts_different_label_sets"
    else:
        relation = "different_observed_counts"
    return {
        "map_relation": relation,
        "replayed_summary_sha256": {
            "before": hashlib.sha256(canonical(a)).hexdigest(),
            "after": hashlib.sha256(canonical(b)).hexdigest(),
        },
        "logical_tpc_labels": coverage(t0, t1),
        "scheduled_sm_labels": coverage(s0, s1),
        "unordered_sm_pairs": coverage(p0, p1),
        "pair_changes_by_shared_tpc": changes(t0, t1, "logical_tpc"),
        "tpc_changes_by_shared_pair": changes(p0, p1, "sm_ids"),
        "partner_changes_by_shared_sm": changes(s0, s1, "sm_id"),
        "assignment_changes_by_shared_partition": changes(order0, order1, "partition"),
        "scope": {
            "same_physical_board_across_suites": None,
            "physical_gpc_tpc": None,
            "confirmed_recovery": False,
            "limits": (
                "Four-mode replay compares observed numeric labels and scheduling coverage. "
                "Labels can be reassigned across suites. Set differences and count deltas "
                "cannot establish board identity, physical location or recovery. "
                "Replay checks internal consistency only. Capture provenance is unverified."
            ),
        },
    }


def compare_files(before, after):
    return compare(json.loads(Path(before).read_bytes()), json.loads(Path(after).read_bytes()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="original green-map.json or suite.json")
    parser.add_argument("after", type=Path, help="second green-map.json or suite.json")
    args = parser.parse_args()
    try:
        result = compare_files(args.before, args.after)
    except (OSError, KeyError, TypeError, ValueError, IndexError) as exc:
        parser.error(f"cannot replay suite pair ({type(exc).__name__})")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
