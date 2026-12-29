"""Recount the two public M-series field comparisons from local numeric exports."""
import argparse
import hashlib
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "references/provenance-review.json"
LAYOUTS = ROOT / "experiments/layouts.json"
OUT = ROOT / "experiments/chain.json"
FIELDS = {"DISABLE": "opt_physical_gpc_tpc", "RECONFIG": "reconf_physical_gpc_tpc"}
VECTORS = ("chain_field_by_gpc", "reported_live_by_gpc", "chain_bits_by_gpc", "per_gpc_csv_by_gpc")
GROUPS = range(12)


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def groups(ids):
    require(isinstance(ids, list) and all(type(g) is int and g in GROUPS for g in ids)
            and ids == sorted(set(ids)), "invalid or duplicate physical GPCs")
    return set(ids)


def layout_words(layout, key, active):
    """Only the active groups have an exported list of physical positions."""
    positions = layout.get(key)
    require(isinstance(positions, list), "missing layout positions")
    words = {g: 0 for g in active}
    for pair in positions:
        require(isinstance(pair, list) and len(pair) == 2, "invalid coordinate")
        g, t = pair
        require(type(g) is int and g in active and type(t) is int and 0 <= t < 6,
                "invalid or disabled layout position")
        require(not words[g] & (1 << t), "duplicate layout position")
        words[g] |= 1 << t
    return words


def stats(pairs):
    # Retain both directions of disagreement even when total populations agree.
    n = len(pairs)
    left = sum(a for a, b in pairs)
    right = sum(b for a, b in pairs)
    both = sum(a & b for a, b in pairs)
    xor = sum(a ^ b for a, b in pairs)
    return dict(bits=n, chain_ones=left, live_ones=right, both_one=both, both_zero=n-both-xor,
                chain_only=left-both, live_only=right-both, xor_bits=xor, matches=n-xor)


def summarize(by_group):
    return {**{k: stats(v) for k, v in by_group.items()},
            "all": stats(by_group["active"] + by_group["disabled"])}


def compare(rows, records):
    """Join by sample ID. Data disagreement is an outcome, never a selection rule."""
    require(isinstance(rows, list) and rows and isinstance(records, dict), "missing M samples")
    ids = [row.get("id") if isinstance(row, dict) else None for row in rows]
    expected = {key for key in records if re.fullmatch(r"M[0-9]+", key)}
    require(all(isinstance(key, str) for key in ids) and len(set(ids)) == len(ids)
            and set(ids) == expected, "duplicate or unpaired sample IDs")
    pairs = {field: {"active": [], "disabled": []} for field in FIELDS}
    differences, group_differences, samples = [], [], {}
    checks = {k: {"bits": 0, "xor_bits": 0, "differences": []} for k in
              ("chain_field_vs_bit_export", "reported_live_vs_gpc_csv", "gpc_csv_vs_layout")}

    def check_copy(name, location, left, right):
        result = checks[name]
        result["bits"] += 1
        if left ^ right:
            result["xor_bits"] += 1
            result["differences"].append(dict(location, left=left, right=right))

    for row in sorted(rows, key=lambda item: item["id"]):
        code = row["id"]
        require(row.get("physical_gpc_order") == "0..11", "unknown physical order")
        active = groups(row.get("active_gpcs"))
        disabled = groups(row.get("disabled_gpcs"))
        require(disabled == set(GROUPS) - active, "incomplete or overlapping group partition")
        layout = records[code]
        require(isinstance(layout, dict), "missing layout record")
        layout_active = groups(layout.get("active_gpcs"))
        mask = layout.get("group_disable")
        require(isinstance(mask, str) and re.fullmatch(r"0x[0-9a-fA-F]{3}", mask)
                and layout_active == {g for g in GROUPS if not int(mask, 16) & (1 << g)},
                "invalid layout group mask")
        if active != layout_active:
            group_differences.append(dict(id=code, provenance_active=sorted(active),
                                          layout_active=sorted(layout_active)))
        samples[code] = {"active_gpcs": sorted(active)}
        for field, key in FIELDS.items():
            data = row.get(field)
            require(isinstance(data, dict), "missing " + field)
            for name in VECTORS:
                words = data.get(name)
                require(isinstance(words, list) and len(words) == 12
                        and all(type(x) is int and 0 <= x < 64 for x in words),
                        "expected twelve six-bit words for " + name)
            layout_masks = layout_words(layout, key, layout_active)
            marks = {"chain_active_ones": [], "live_active_ones": [], "xor_by_gpc": []}
            samples[code][field] = marks
            for g in GROUPS:
                kind = "active" if g in active else "disabled"
                marks["xor_by_gpc"].append(data[VECTORS[0]][g] ^ data[VECTORS[1]][g])
                for t in range(6):
                    chain, live, exported, csv = ((data[name][g] >> t) & 1 for name in VECTORS)
                    location = dict(id=code, field=field, group=kind, gpc=g, tpc=t)
                    pairs[field][kind].append((chain, live))
                    if chain ^ live:
                        differences.append(dict(location, chain=chain, live=live))
                    check_copy("chain_field_vs_bit_export", location, chain, exported)
                    check_copy("reported_live_vs_gpc_csv", location, live, csv)
                    if g in active:
                        if chain:
                            marks["chain_active_ones"].append([g, t])
                        if live:
                            marks["live_active_ones"].append([g, t])
                        if g in layout_active:
                            check_copy("gpc_csv_vs_layout", location, csv, (layout_masks[g] >> t) & 1)
    totals = {k: [pair for field in pairs.values() for pair in field[k]] for k in ("active", "disabled")}
    return dict(fields={field: summarize(data) for field, data in pairs.items()},
                totals=summarize(totals), differences=differences, cross_checks=checks,
                layout_group_differences=group_differences, samples=samples)


def report():
    source, layouts = SOURCE.read_bytes(), LAYOUTS.read_bytes()
    provenance = json.loads(source)
    rows = provenance["findings"]["M_chain_comparison"]["rows"]
    data = compare(rows, json.loads(layouts)["records"])
    return {
        "scope": "Public decoded fields vs reported live fields on the same samples. "
                 "Shared mappings and copies provide no independent hardware trials or proof of physical fuses.",
        "method": "Primary pairs use chain_field_by_gpc and reported_live_by_gpc. "
                  "Group membership follows provenance. Layout positions cover common active groups only. "
                  "Cross-checks do not contribute to totals. Coordinates are physical [GPC,TPC].",
        "inputs_sha256": {str(path.relative_to(ROOT).as_posix()): hashlib.sha256(raw).hexdigest()
                          for path, raw in ((SOURCE, source), (LAYOUTS, layouts))},
        "upstream": provenance["versions"]["m"],
        **data,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the saved report without writing it")
    args = parser.parse_args()
    result = report()
    encoded = (json.dumps(result, indent=2) + "\n").encode()
    if args.check:
        require(OUT.read_bytes() == encoded, "chain report changed")
    else:
        OUT.write_bytes(encoded)
    for field, counts in result["fields"].items():
        print(field, "active", counts["active"], "disabled", counts["disabled"])
    print("Total", result["totals"]["all"])
