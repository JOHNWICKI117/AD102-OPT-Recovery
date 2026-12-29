"""Offline AD102 ssdiag log checker. No GPU or driver API calls."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ARRAYS = "STATUS OPT CTRL DEFECTIVE DISABLE_CP RECONF OVR".split()
MASKS = "STAT_GPC OPT_GPC_DISABLE OPT_GPC_DEFECTIVE".split()
HEADER = re.compile(r"(?m)^[ \t]*TPC die:\s*(\w+)(.*)$")
WORD = re.compile(r"0[xX][0-9a-fA-F]{1,8}")
GPCS, WIDTH = 12, 6


def parse_words(body, issues):
    raw = {}
    for name in ARRAYS + MASKS:
        array = name in ARRAYS
        pattern = r"\b" + name + r"\s*=\s*" + (r"\[([^\[\]]*)\]" if array else r"(\S+)")
        matches = re.findall(pattern, body)
        count = GPCS if array else 1
        if len(matches) != 1:
            issues.append(f"{name}: expected one field, found {len(matches)}")
            values = [None] * count
        else:
            tokens = [s.strip() for s in matches[0].split(",")]
            if len(tokens) != count:
                # Without explicit indices, even the preceding slots could be shifted.
                issues.append(f"{name}: expected {count} words, found {len(tokens)}")
                values = [None] * count
            else:
                values = []
                for i, token in enumerate(tokens):
                    n = int(token, 16) if WORD.fullmatch(token) else None
                    if n is None or n >= 1 << (WIDTH if array else GPCS):
                        issues.append(f"{name}[{i}]: malformed, unreadable or out of width")
                        n = None
                    values.append(n)
        raw[name] = values if array else values[0]
    return raw


def decode(body):
    issues = []
    raw = parse_words(body, issues)
    groups = raw["STAT_GPC"]
    if groups != raw["OPT_GPC_DISABLE"]:
        issues.append("Group status and OPT differ; group state needs review")
    if raw["OPT_GPC_DEFECTIVE"] not in (None, 0) and groups is not None:
        if raw["OPT_GPC_DEFECTIVE"] & ~groups:
            issues.append("Active GPC has a group defect marker")
    whole, protected, opt_only, rec_only, rows = [], [], [], [], []
    for g in range(GPCS):
        off = None if groups is None else bool(groups & (1 << g))
        if off:
            whole.append(g)
        s, opt, ctrl, d, cp, rec, ovr = (raw[k][g] for k in ARRAYS)
        active = 0 if off else None if off is None or s is None else WIDTH - s.bit_count()
        valid = None not in (s, opt, ctrl, d, cp, rec, ovr, off, raw["OPT_GPC_DEFECTIVE"])
        if valid and s != (opt | ctrl | (rec & ~ovr)):
            issues.append(f"GPC{g}: STATUS does not fit layer model")
            valid = False
        if valid and not off and (d | cp) & ~s:
            issues.append(f"GPC{g}: active TPC has a protection marker")
            valid = False
        cells = []
        for t in range(WIDTH):
            bit, loc = 1 << t, f"GPC{g}.TPC{t}"
            if any(x is not None and x & bit for x in (d, cp)):
                cell = "DEF"
                protected.append(loc)
            elif not valid:
                cell = "UNKNOWN"
            elif off:
                cell = "GROUP"
            elif not s & bit:
                cell = "ON"
            elif raw["OPT_GPC_DEFECTIVE"] & (1 << g):
                cell = "GROUP_DEFECT"
            elif ctrl & bit:
                cell = "CTRL"
            elif (opt & rec) & bit:
                cell = "MIXED"
            elif opt & bit:
                cell = "OPT"
                opt_only.append(loc)
            else:
                cell = "REC"
                rec_only.append(loc)
            cells.append(cell)
        rows.append({"gpc": g, "whole_disabled": off, "active_tpc": active,
                     "expected_sm": None if active is None else 2 * active, "cells": cells})
    counts = [r["active_tpc"] for r in rows]
    active = None if None in counts else sum(counts)
    sm = None if active is None else active * 2
    if active == 0:
        issues.append("No active TPCs in log")
    totals = re.findall(r"(?m)^\s*total:\s*(\d+)/(\d+) TPC active = (\d+)/(\d+) SM", body)
    if len(totals) > 1 or (totals and tuple(map(int, totals[0])) != (active, 72, sm, 144)):
        issues.append("Printed total disagrees with masks or is repeated")
    matrix = re.findall(r"(?m)^[ \t]*GPC(\d+)[ \t]+(\[.*\])\s+(\d+) TPC / (\d+) SM", body)
    if matrix:
        if sorted(int(m[0]) for m in matrix) != list(range(GPCS)):
            issues.append("Incomplete or duplicate printed matrix rows")
        else:
            for index, tags, n, m in matrix:
                row = rows[int(index)]
                expected = [c if c in {"ON", "REC", "DEF"} else "OFF" for c in row["cells"]]
                labels = [s.strip() for s in re.findall(r"\[([^\]]+)\]", tags)]
                if labels != expected or (int(n), int(m)) != (row["active_tpc"], row["expected_sm"]):
                    issues.append(f"GPC{index}: printed matrix needs review")
    return {"active_tpc": active, "expected_sm": sm, "whole_gpcs": whole if groups is not None else None,
            "opt_only": opt_only, "reconf_only": rec_only, "protected": protected,
            "rows": rows, "issues": issues, "raw": raw}


def analyze(data):
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    text = re.sub(r"\x1b\[[0-9;]*m", "", data.decode(encoding))
    headers = list(HEADER.finditer(text))
    if not headers:
        raise ValueError("No 'TPC die:' block found")
    blocks = []
    for i, h in enumerate(headers):
        if h.group(1) != "AD102":
            raise ValueError("Only AD102 log blocks are supported")
        tail = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        body = re.split(r"(?m)^[ \t]*(?:--- |===== |VERDICT )", text[h.end():tail], maxsplit=1)[0]
        block = decode(body)
        die_id = re.search(r"\bdie=(0x\w+)", h.group(2))
        geom = re.search(r"(\d+) GPC x (\d+) TPC x (\d+) SM", h.group(2))
        if die_id and die_id.group(1) != "0x192":
            block["issues"].append("Inconsistent die ID")
        if geom and geom.groups() != ("12", "6", "2"):
            block["issues"].append("Inconsistent geometry")
        block["line"] = text.count("\n", 0, h.start()) + 1
        blocks.append(block)
    agreed = all(b["raw"] == blocks[0]["raw"] for b in blocks)
    return {"source_sha256": hashlib.sha256(data).hexdigest(), "block_count": len(blocks),
            "same_masks": agreed, "consistent": agreed and not any(b["issues"] for b in blocks),
            "blocks": blocks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    try:
        result = analyze(args.input.read_bytes())
        payload = json.dumps(result, indent=2) + "\n"
        if args.output:
            if args.output.exists() and args.input.samefile(args.output):
                raise ValueError("Input and output must differ")
            args.output.write_text(payload, encoding="utf-8")
        else:
            sys.stdout.write(payload)
        return 0 if result["consistent"] else 1
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
