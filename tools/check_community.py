"""Offline replay of public sample A, limited to five per-GPC vectors.

python -B tools/check_community.py               # verify the tracked CSVs and report
python -B tools/check_community.py --write       # rebuild only the report
python -B tools/check_community.py --extract DIR # DIR contains both pinned text files

Full logs are never copied to the project. All reported counts refer to the
published sample, not to a local device. Python 3.10+ and the standard library.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUBSETS = ROOT / "references" / "community"
REPORT = ROOT / "experiments" / "community-a.json"
COMMIT = "3a2144d24ebd7118f0087cd62a22d58d1f9511b3"
BASE = ("https://github.com/physicsdolphin/nv-uefi-unlocker/blob/" + COMMIT +
        "/docs/evidence/issue237-2689-gpc8-ovr-race-1228/")
FIELDS = ("OPT", "RECONF", "CTRL", "OVR", "STATUS")
GPCS = 12
PINS = {
    "before": {
        "file": "AD102_ovr_race.txt", "source_lines": list(range(5, 17)),
        "sha256": "1bb7f189e51d62ec5ad27822459c8e5cf532ed0a1dade5a9294d1ee12bc80421",
        "git_blob_sha1": "acbcc9b3828373b3b5d6ac0df83273322ae63275",
        "csv_sha256": "7a459b8ffd477407d89fc67f8290733c42308fc93c84ab23447cc43f84ac0113",
    },
    "after": {
        "file": "AD102_post_unlock.txt", "source_lines": [628, 630],
        "sha256": "22397b291e05cccc6a9f54d0625dfbc0800d9d0dedd26de4143d902d3b872bb4",
        "git_blob_sha1": "213f3b1f1c6cf87bd2ceb145254b7cc77de57b85",
        "csv_sha256": "dfbadd995f6d0665bab1669304a7f77224173ef449fd998ce32a74ecc4bcc0a7",
    },
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def csv_path(stage):
    return SUBSETS / f"community-a-{stage}.csv"


def subset(stage, data):
    """Verify the original bytes, then retain numeric topology only."""
    pin = PINS[stage]
    require(hashlib.sha256(data).hexdigest() == pin["sha256"], f"source mismatch: {stage}")
    obj = b"blob %d\0" % len(data) + data
    require(hashlib.sha1(obj).hexdigest() == pin["git_blob_sha1"], f"blob mismatch: {stage}")
    text = data.decode("utf-8").splitlines()
    lines = [text[i - 1] for i in pin["source_lines"]]
    if stage == "before":
        rows = []
        for i, line in enumerate(lines):
            match = re.fullmatch(r"\s*GPC\s*(\d+)\s+((?:0x[0-9a-fA-F]{8}\s*){5})", line)
            require(match and int(match[1]) == i, f"invalid GPC row {i}")
            rows.append([int(v, 16) for v in match[2].split()])
    else:
        vectors = []
        for field in FIELDS:
            matches = re.findall(rf"\b{field}=\[([^\]]+)\]", " ".join(lines))
            require(len(matches) == 1, f"missing or duplicate field: {field}")
            values = [int(value, 16) for value in matches[0].split(",")]
            require(len(values) == GPCS, f"invalid vector length: {field}")
            vectors.append(values)
        rows = list(zip(*vectors, strict=True))
    csv = ["GPC," + ",".join(FIELDS)]
    csv.extend(",".join(map(str, (i, *row))) for i, row in enumerate(rows))
    content = ("\n".join(csv) + "\n").encode("ascii")
    require(hashlib.sha256(content).hexdigest() == pin["csv_sha256"], "unexpected subset")
    return content


def extract(before, after):
    outputs = [subset("before", before), subset("after", after)]
    SUBSETS.mkdir(parents=True, exist_ok=True)
    for stage, content in zip(("before", "after"), outputs, strict=True):
        csv_path(stage).write_bytes(content)


def load_rows(stage):
    raw = csv_path(stage).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PINS[stage]["csv_sha256"], "CSV hash mismatch")
    header, *records = raw.decode("ascii").splitlines()
    require(header == "GPC," + ",".join(FIELDS) and len(records) == GPCS, "bad dimensions")
    rows = []
    for i, record in enumerate(records):
        gpc, *values = map(int, record.split(","))
        require(i == gpc and len(values) == len(FIELDS), "unexpected GPC index or field count")
        require(all(0 <= v <= 0x3f for v in values), "not a six-bit value")
        rows.append(dict(zip(FIELDS, values, strict=True)))
    return rows


def report():
    stages = {key: load_rows(key) for key in PINS}
    summary = {}
    for stage, rows in stages.items():
        active = [6 - row["STATUS"].bit_count() for row in rows]
        mismatch = [i for i, r in enumerate(rows) if r["STATUS"] !=
                    (r["OPT"] | r["CTRL"] | (r["RECONF"] & ~r["OVR"]))]
        pin = PINS[stage]
        summary[stage] = {
            **pin, "source_url": BASE + pin["file"],
            "csv": csv_path(stage).relative_to(ROOT).as_posix(),
            "active_tpc_by_status": active, "total_tpc_by_status": sum(active),
            "model_mismatch_gpcs": mismatch,
        }
    changes = [{"gpc": i, "field": field, "before": a[field], "after": b[field]}
               for i, (a, b) in enumerate(zip(stages["before"], stages["after"], strict=True))
               for field in FIELDS if a[field] != b[field]]
    return {
        "scope": "Public AD102 sample A only. The first scan is not an independent cold baseline.",
        "commit": COMMIT,
        "source_hash_reference": BASE + "README.md#L40-L41",
        "format": "1-based source lines, zero-based physical GPC, decimal CSV values, ASCII LF",
        "fields": list(FIELDS),
        "model": "STATUS = OPT | CTRL | (RECONF & ~OVR)",
        "sources": summary,
        "words_compared": GPCS * len(FIELDS),
        "words_changed": len(changes),
        "changes": changes,
        "limitations": "Five fields only. No statement about defect flags, local topology, CUDA execution, or stability.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="verify saved report (default)")
    group.add_argument("--write", action="store_true", help="rebuild report from pinned CSVs")
    group.add_argument("--extract", type=Path, help="local directory containing the two source logs")
    args = parser.parse_args()
    if args.extract:
        extract(*[(args.extract / pin["file"]).read_bytes() for pin in PINS.values()])
    result = report()
    encoded = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if args.extract or args.write:
        REPORT.write_bytes(encoded)
    else:
        require(REPORT.read_bytes() == encoded, "saved community report differs from replay")
    print("Public sample A:", result["words_compared"], "words compared,", result["changes"])


if __name__ == "__main__":
    main()
