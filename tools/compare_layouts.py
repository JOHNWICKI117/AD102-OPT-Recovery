"""Compare AD102 layouts offline. Rank means position in sorted enabled GPCs only."""
import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import combinations
import json
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments/layouts.json"
FIELDS = "STATUS OPT CTRL DEFECTIVE DISABLE_CP RECONF OVR".split()
GPC = "STAT_GPC OPT_GPC_DISABLE OPT_GPC_DEFECTIVE".split()
PUBLIC = "https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/map/"
# Per-die rows 2-5 plus transposed numeric columns from per_gpc.csv in GPC order.
# Omit die IDs and contributor names. No STATUS/CTRL/OVR are provided in this CSV.
# code, product, vbios, first row, disable mask, TPC count, enabled IDs,
# gpc_disabled, gpc_defective, tpc_disable, tpc_defective, tpc_disable_cp, tpc_reconfig
PUBLIC_ROWS = [
    ("M1", "MSI AD102 RTX 4070 Ti SUPER", "95.02.6C.00.3E", 2, 63, 33,
     [6, 7, 8, 9, 10, 11],
     [1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
     [63, 63, 63, 63, 63, 63, 1, 1, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0]),
    ("M2", "ASUS PRIME-RTX4070TIS", "95.02.6C.00.94", 14, 969, 33,
     [1, 2, 4, 5, 10, 11],
     [1, 0, 0, 1, 0, 0, 1, 1, 1, 1, 0, 0],
     [0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0],
     [63, 1, 1, 63, 0, 0, 63, 63, 63, 63, 0, 0],
     [0, 0, 0, 16, 0, 0, 16, 63, 32, 8, 0, 0],
     [0, 0, 0, 16, 0, 0, 16, 63, 32, 8, 0, 0],
     [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0]),
    ("M3", "GALAX AD102 RTX 4070 Ti SUPER", "95.02.6C.00.A5", 26, 95, 33,
     [5, 7, 8, 9, 10, 11],
     [1, 1, 1, 1, 1, 0, 1, 0, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0],
     [63, 63, 63, 63, 63, 1, 63, 1, 0, 0, 0, 0],
     [0, 0, 1, 0, 0, 0, 63, 0, 0, 0, 0, 0],
     [0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0]),
    ("M4", "GALAX AD102 RTX 4070 Ti SUPER", "95.02.6C.00.82", 38, 95, 33,
     [5, 7, 8, 9, 10, 11],
     [1, 1, 1, 1, 1, 0, 1, 0, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
     [63, 63, 63, 63, 63, 1, 63, 1, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 32, 0, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 32, 0, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0]),
]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_word(x, bits):
    require(type(x) is int and 0 <= x < 1 << bits, f"invalid {bits}-bit mask")
    return x


def enabled(mask):
    check_word(mask, 12)
    return [g for g in range(12) if not mask & (1 << g)]


def locate(groups, words):
    return [[r, t] for r, g in enumerate(groups) for t in range(6) if words[g] & (1 << t)]


def rank_layout(mask, opt, rec, protected):
    groups = enabled(mask)
    for seq in (opt, rec, protected):
        require(len(seq) == 12, "wrong number of GPCs")
        for value in seq:
            check_word(value, 6)
    left, right = locate(groups, opt), locate(groups, rec)
    flags = locate(groups, protected)
    matched = (len(groups) == 6 and left == [[0, 0], [1, 0]] and right == [[2, 0]]
               and not flags)
    return {"group_disable": f"0x{mask:03x}", "active_gpcs": groups,
            "opt_rank_tpc": left, "reconf_rank_tpc": right,
            "opt_physical_gpc_tpc": [[groups[r], t] for r, t in left],
            "reconf_physical_gpc_tpc": [[groups[r], t] for r, t in right],
            "active_protection_rank_tpc": flags, "matches_rank_pattern": matched}


def full(raw):
    for name in GPC:
        check_word(raw[name], 12)
    for name in FIELDS:
        require(len(raw[name]) == 12, "wrong number of GPCs")
        for word in raw[name]:
            check_word(word, 6)
    mask = raw["STAT_GPC"]
    require(raw["OPT_GPC_DISABLE"] == mask, "group mask disagreement")
    require(not raw["OPT_GPC_DEFECTIVE"] & ~mask, "group defect on enabled GPC")
    flags = [x | y for x, y in zip(raw["DEFECTIVE"], raw["DISABLE_CP"])]
    row = rank_layout(mask, raw["OPT"], raw["RECONF"], flags)
    groups = row["active_gpcs"]
    for g, status in enumerate(raw["STATUS"]):
        expected = raw["OPT"][g] | raw["CTRL"][g] | (raw["RECONF"][g] & ~raw["OVR"][g])
        require(status == expected, f"GPC{g} STATUS inconsistent")
    row["control_rank_tpc"] = locate(groups, raw["CTRL"])
    row["override_rank_tpc"] = locate(groups, raw["OVR"])
    row["effective_off_rank_tpc"] = locate(groups, raw["STATUS"])
    row["active_tpc"] = len(groups) * 6 - len(row["effective_off_rank_tpc"])
    row["matches_rank_pattern"] &= not row["control_rank_tpc"]
    return row


def public_records():
    records = {}
    for index, entry in enumerate(PUBLIC_ROWS, 2):
        key, card, version, line, mask, total, seq, disabled, bad, opt, defect, cp, rec = entry
        require(len(disabled) == len(bad) == len(defect) == len(cp) == 12, "CSV GPC count")
        require(sum(check_word(b, 1) << g for g, b in enumerate(disabled)) == mask,
                "per_die/per_gpc mask mismatch")
        require(seq == enabled(mask) and not any(bad[g] for g in seq), "unexpected enabled set")
        flags = [check_word(d, 6) | check_word(c, 6) for d, c in zip(defect, cp)]
        row = rank_layout(mask, opt, rec, flags)
        require(sum(6 - (opt[g] | rec[g]).bit_count() for g in seq) == total, "CSV count mismatch")
        row.update(source="per_gpc.csv and per_die.csv only", card=card, vbios=version,
                   per_die_line=index, per_gpc_lines=[line, line + 11], stated_active_tpc=total)
        records[key] = row
    return records


# Published decode-table excerpts. N numbers follow the source's summary IDs.
# Sorted by the summary, not by the order the text decoder prints them.
SUMMARY = "https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/results/"
DECODED = [
    # Summary ID, first whole-group line (decode.txt), mask, disabled groups,
    # two DISABLE (GPC,TPC) pairs, one RECONFIG (GPC,TPC) pair.
    (3, 241, 0x03F, [0, 1, 2, 3, 4, 5], [(6, 0), (7, 0)], (8, 0)),
    (4, 126, 0x03F, [0, 1, 2, 3, 4, 5], [(6, 0), (7, 0)], (8, 0)),
    (5, 206, 0x81F, [0, 1, 2, 3, 4, 11], [(5, 0), (6, 0)], (7, 0)),
    (6, 90, 0x03F, [0, 1, 2, 3, 4, 5], [(6, 0), (7, 0)], (8, 0)),
    (7, 159, 0x837, [0, 1, 2, 4, 5, 11], [(3, 0), (6, 0)], (7, 0)),
]


def checked_pair(pair, groups):
    require(isinstance(pair, (list, tuple)) and len(pair) == 2, "explicit GPC and TPC required")
    g, t = pair
    require(type(g) is int and g in groups, "missing or inactive physical GPC")
    require(type(t) is int and 0 <= t < 6, "missing or invalid TPC")
    return [g, t]


def decoded_records(entries=DECODED):
    records = {}
    for number, line, mask, off, opt, rec in entries:
        groups = enabled(mask)
        require(off == [g for g in range(12) if g not in groups] and len(groups) == 6,
                "summary and decode disagree")
        require(isinstance(opt, (list, tuple)) and len(opt) == 2, "expected two DISABLE pairs")
        require(f"N{number}" not in records, "duplicate summary ID")
        physical = [checked_pair(pair, groups) for pair in (*opt, rec)]
        require(len(set(map(tuple, physical))) == 3, "duplicate GPC/TPC pair")
        # Preserve TPC IDs exactly. Only GPC IDs are converted to sorted active ranks.
        left = sorted([groups.index(g), t] for g, t in physical[:2])
        right = [[groups.index(g), t] for g, t in physical[2:]]
        records[f"N{number}"] = {
            "source": "summary.md and decode.txt excerpts", "summary_line": number + 6,
            "decode_lines": [line, line + 8], "group_disable": f"0x{mask:03x}",
            "cut_lines": {"DISABLE": [line + 6, line + 7], "RECONFIG": line + 8},
            "active_gpcs": groups, "opt_physical_gpc_tpc": physical[:2],
            "reconf_physical_gpc_tpc": physical[2:], "opt_rank_tpc": left,
            "reconf_rank_tpc": right, "stated_sm": 66,
            "matches_rank_pattern": len(groups) == 6 and left == [[0, 0], [1, 0]] and right == [[2, 0]]
        }
    return records


def conditions():
    # Six active GPCs out of twelve. The first three physical IDs define a triple.
    triples = Counter(gs[:3] for gs in combinations(range(12), 6))
    return {"group_masks": sum(triples.values()), "distinct_physical_triples": len(triples),
            "masks_per_triple_by_third_gpc": {str(g): comb(11 - g, 3) for g in range(2, 9)},
            "fixed_mask_two_opt_one_rec_distinct_gpcs_tpc0": comb(6, 2) * 4,
            "fixed_mask_if_tpc_index_free": comb(6, 2) * 4 * 6 ** 3}


def compare():
    inputs = {}
    def read(name):
        data = (ROOT / name).read_bytes()
        inputs[name] = hashlib.sha256(data).hexdigest()
        return json.loads(data)
    records = {}
    for key, file, kind in (("H", "local-history", "historical text"),
                             ("S", "screenshot", "manual transcription")):
        sample = read(f"experiments/{file}.json")
        require(sample["consistent"] and sample["same_masks"], "inconsistent input blocks")
        block = sample["blocks"][0]
        row = full(block["raw"])
        require(row["active_tpc"] == block["active_tpc"] == block["expected_sm"] // 2
                and block["expected_sm"] % 2 == 0, "summary mismatch")
        row.update(source=kind)
        records[key] = row
    community = read("references/community/c-paired.json")
    files = community["files"]
    require(len(files) == 6 and community["gpu"]["die"] == "AD102"
            and community["gpu"]["pci_id"].lower() == "10de:2689", "unexpected C fixture")
    stages = []
    for i in (0, 2, 4):
        scan, runtime = files[i:i+2]
        prefix = "post_" if i else "pre_"
        require(all(f["target_bdf_match"] is True and f["role"].startswith(prefix)
                    for f in (scan, runtime)), "target or phase ambiguity")
        row = full(scan["raw"])
        require(row["active_tpc"] == scan["gr_unit_tpc"] == scan["reported_tpc"]
                and row["active_tpc"] * 2 == scan["reported_sm"] == runtime["cuda_sm_count"],
                "cross-check discrepancy")
        row.update(source=scan["role"], cuda_attribute_16=runtime["cuda_sm_count"])
        stages.append(row)
    require(files[2]["raw"] == files[4]["raw"], "post-state repeats differ")
    records["C"] = stages[0]
    records.update(public_records())
    records.update(decoded_records())
    aliases = defaultdict(list)
    for key, row in records.items():
        aliases[row["group_disable"]].append(key)
    return {
        "meaning": "Zero-based rank among enabled physical GPCs in ascending order. Not a hardware ID.",
        "scope": "H/S/C pre-state plus four partial public CSV comparisons and five decode excerpts. No independence claim.",
        "inputs_sha256": inputs,
        "public_csv": {
            "per_gpc": {"url": PUBLIC + "per_gpc.csv", "git_blob_sha1": "f0fe71af0aeb6a1cf6ec692bc6fbee9163b4658e"},
            "per_die": {"url": PUBLIC + "per_die.csv", "git_blob_sha1": "cad121dfda64e731afdae662904b6e97b4cfd25c"},
            "fields": "tpc_disable and tpc_reconfig treated as position proxies, not full planes"},
        "public_decode": {
            "summary": {"url": SUMMARY + "summary.md", "git_blob_sha1": "7dd75c901f4f61c2fcdb82142ec5c778c17a5b79"},
            "text": {"url": SUMMARY + "decode.txt", "git_blob_sha1": "a24bbed094629d37cf31618bb62ba7287065c6ab"}},
        "records": records, "C_post_repeats_excluded_from_counts": stages[1:],
        "mask_groups": dict(aliases), "distinct_masks": len(aliases),
        "distinct_physical_cut_layouts": len({
            (tuple(map(tuple, row["opt_physical_gpc_tpc"])),
             tuple(map(tuple, row["reconf_physical_gpc_tpc"]))) for row in records.values()}),
        "counterexamples": [key for key, row in records.items() if not row["matches_rank_pattern"]],
        "excluded": ["A overlaps S layout", "B overlaps H layout", "Reddit ES narrative only"],
        "conditional_counts": conditions()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    content = json.dumps(compare(), indent=2) + "\n"
    if args.check:
        if OUT.read_text(encoding="utf-8") != content:
            raise SystemExit("Stale layouts.json")
        print("Layout comparison matches stored result")
    else:
        OUT.write_text(content, encoding="utf-8", newline="\n")
        print("Updated experiments/layouts.json")
