"""Offline consistency check for the redacted public AD102 sample C.

Only the supplied JSON is read. The original HTTP files are not present:
their recorded hashes are checked against the extraction manifest, not rehashed.
"""
import json
from pathlib import Path
import sys

SAMPLE = Path(__file__).resolve().parents[1] / "references/community/c-paired.json"
COMMENT = "https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8189344115"
GPU = {"die": "AD102", "pci_id": "10de:2689", "subsystem": "15007377", "vbios": "95.02.6c.00.8b", "driver": "582.99"}
VECTORS = ("STATUS", "OPT", "CTRL", "DEFECTIVE", "DISABLE_CP", "RECONF", "OVR")
MASKS = ("STAT_GPC", "OPT_GPC_DISABLE", "OPT_GPC_DEFECTIVE")
GPCS, WIDTH = 12, 6
# Keys and original attachment hashes, in chronological pairs. The final pair
# describes the same post state through another diagnostic version and JSON.
SOURCES = (
    ("pre_ssdiag_0.9.12-ad102.1", "36971529/preflight-20261229-214323-ssdiag-readonly.txt",
     "a137562aa6baabb0df3e42b77398a7b1bff0fdbc73549c608aa2bfc61ba5fcbf", 57153, [639, 653, 654, 655, 656, 672, 673]),
    ("pre_cuda_attr16", "36971537/preflight-20261229-214323-runtime-sm.txt",
     "765e133bb115bf6a9a1e38faedc8c0a3ca2b92da6b61be1bd82d4d6980dc31cd", 579, [7]),
    ("post_ssdiag_0.9.12-ad102.1", "36971536/postcheck-20261229-214345-ssdiag-readonly.txt",
     "bad7a4d2bfa16eba0c3514b8d074edcdff720d7c0bbbd3c7491c30b1a12d8b49", 57136, [639, 653, 654, 655, 656, 672, 673]),
    ("post_cuda_attr16", "36971532/postcheck-20261229-214345-runtime-sm.txt",
     "e8149b8dc40e80865c954fc960d1111fd02241b24f6c99100e70e93b7c33dec6", 579, [7]),
    ("post_ssdiag_0.9.13", "36971528/postcheck-20261229-214345-ssdiag-0913-readonly.txt",
     "88d996a6b974a42dc54d810f781507cd9451fca5984a6d6aa376253ea37aa202", 57365, [655, 669, 670, 671, 672, 688, 689]),
    ("post_cuda_json", "36971535/runtime-sm-20261229-214348-result.json",
     "b1fe57d8c559b51ab193b549c50e45a4fb7a9c254d7bbb6aaaa4b9d40c4fcaad", 1826, [16]),
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def bounded(value, width):
    return type(value) is int and 0 <= value < 1 << width


def phase(log, cuda):
    raw = log.get("raw")
    require(isinstance(raw, dict) and set(raw) == set(VECTORS + MASKS), "incorrect fields")
    for key in VECTORS:
        v = raw[key]
        require(isinstance(v, list) and len(v) == GPCS and all(bounded(x, WIDTH) for x in v),
                f"{key}: expected twelve unsigned six-bit words")
    require(all(bounded(raw[k], GPCS) for k in MASKS), "invalid group mask width")
    groups = raw["STAT_GPC"]
    require(groups == raw["OPT_GPC_DISABLE"] == 0x90F and raw["OPT_GPC_DEFECTIVE"] == 0x801,
            "not sample C group masks")
    active, protected, opt, rec = [], 0, [], []
    for g in range(GPCS):
        s, p, c, d, cp, r, o = (raw[k][g] for k in VECTORS)
        require(s == (p | c | (r & ~o)), f"GPC{g}: layer disagreement")
        disabled = bool(groups & (1 << g))
        require(not disabled or s == 63, f"GPC{g}: unexpected group-disabled row")
        require(not ((d | cp) & ~s), f"GPC{g}: protection on active cell")
        active.append(0 if disabled else WIDTH - s.bit_count())
        protected += (d | cp).bit_count()
        if disabled:
            continue
        for t in range(WIDTH):
            bit = 1 << t
            if (d | cp | c) & bit:
                continue
            if p & bit and not (r & bit):
                opt.append(f"GPC{g}.TPC{t}")
            elif (r & ~o & bit) and not (p & bit):
                rec.append(f"GPC{g}.TPC{t}")
    for k, first in (("DEFECTIVE", 63), ("DISABLE_CP", 40)):
        require(raw[k] == [first, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 63], f"{k}: unexpected map")
    tpc = sum(active)
    counts = [(log, "gr_unit_tpc", tpc), (log, "reported_tpc", tpc),
              (log, "reported_sm", 2 * tpc), (cuda, "cuda_sm_count", 2 * tpc)]
    for record, field, expected in counts:
        require(type(record.get(field)) is int and record[field] == expected, field + " mismatch")
    return {"diagnostic": log["role"].split("_", 2)[2], "active_by_gpc": active,
            "active_tpc": tpc, "cuda_sm_count": cuda["cuda_sm_count"], "opt_only": opt,
            "reconf_only": rec, "protected_union": protected}


def validate(data):
    require(isinstance(data, dict) and data.get("source") == COMMENT and data.get("gpu") == GPU,
            "unrelated report or GPU identity")
    files = data.get("files")
    require(isinstance(files, list) and len(files) == len(SOURCES), "incomplete attachment set")
    for f, (role, path, sha, size, lines) in zip(files, SOURCES):
        require(isinstance(f, dict) and f.get("role") == role and f.get("target_bdf_match") is True,
                "version, role or target mismatch")
        require(f.get("url") == "https://github.com/user-attachments/files/" + path
                and f.get("sha256") == sha and f.get("bytes") == size and f.get("lines_1based") == lines,
                f"{role}: attachment provenance changed")
    phases = [phase(files[i], files[i + 1]) for i in (0, 2, 4)]
    pre, post, repeat = [files[i]["raw"] for i in (0, 2, 4)]
    require(post == repeat, "post-state arrays differ between diagnostic versions")
    changes = [(k, g, pre[k][g], post[k][g]) for k in VECTORS for g in range(GPCS)
               if pre[k][g] != post[k][g]]
    require(changes == [("STATUS", 6, 1, 0), ("OVR", 6, 0, 1)], "unexpected paired changes")
    require(pre["OPT"] == [63, 63, 63, 63, 1, 1, 0, 0, 63, 0, 0, 63] and
            pre["CTRL"] == pre["OVR"] == [0] * GPCS and
            pre["RECONF"] == [0] * 6 + [1] + [0] * 5, "incompatible initial topology")
    require([x["cuda_sm_count"] for x in phases] == [66, 68, 68]
            and all(x["opt_only"] == ["GPC4.TPC0", "GPC5.TPC0"] for x in phases)
            and [x["reconf_only"] for x in phases] == [["GPC6.TPC0"], [], []],
            "unexpected classification or counts")
    return {"ok": True, "sample": "C", "scope": "offline paired masks and CUDA attribute 16",
            "source_event_count": 1, "sm_id_and_arithmetic_verified": False,
            "original_attachments_rehashed": False, "opt_changed": False,
            "paired_changes": [f"{key}[{g}]" for key, g, _, _ in changes],
            "phases": dict(zip(("pre", "post", "post_recheck"), phases))}


def main():
    try:
        result = validate(json.loads(SAMPLE.read_bytes()))
    except (OSError, ValueError) as error:
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
