"""Offline replay of redacted GR count fields."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments/gr-history.json"
def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def decode(data):
    return data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")


def single(items):
    require(len(items) == 1, "ambiguous or missing evidence")
    return items[0]


def match(text, regex):
    return single(list(re.finditer(regex, text, flags=re.M | re.I)))


def active(mask):
    require(type(mask) is int and 0 <= mask < 4096, "invalid AD102 group mask")
    return [i for i in range(12) if not mask & (1 << i)]


def parse_gr(text):
    """Accept a single AD102 block with full dense mapping and complete counts."""
    match(text, r"^\s*TPC die: AD102\b.*12 GPC x 6 TPC x 2 SM\b")
    group = match(text, r"^\s*STATUS=\[([^\]]+)\].*?\bSTAT_GPC=(0x[\da-f]+)\s*$")
    mask = int(group[2], 16)
    status = [int(v.strip(), 16) for v in group[1].split(",")]
    groups = active(mask)
    note = match(text, r"^\s*TOPO NOTE: GR_GPC_WINDOW .*mapped via STATUS_OPT_GPC active_mask=(0x[\da-f]+) \(([^)]+)\)")
    require(int(note[1], 16) == mask ^ 4095, "active mask mismatch")
    require(note[2] == ",".join(f"unit{i}->GPC{g}" for i, g in enumerate(groups)),
            "inconsistent label note")
    topo = match(text, r"^\s*GR_TOPO_\w+ 0x[\da-f]+ = (0x[\da-f]{8}) \(gpc_count=(\d+)\b")
    header = match(text, r"^\s*GR_GPC_WINDOW 0x[^\n]+UNITS low5=TPC_COUNT")
    total = match(text, r"^\s*GR_UNIT_TPC sum=(\d+) \(readable (\d+)/(\d+) GPCs\)\s+"
                        r"STATUS_OPT_TPC_GPC active=(\d+)/72 \(MATCH\)\s*$")
    require(header.end() < total.start(), "misplaced GR summary")
    unit_lines = [s.strip() for s in text[header.end():total.start()].splitlines()[1:] if s.strip()]
    words, printed, labels = [], [], []
    for index, line in enumerate(unit_lines):
        row = re.match(r"(?:unit(\d+)->)?GPC(\d+)\s+UNITS 0x[\da-f]{8}=(0x[\da-f]{8}) tpc=(\d+)\b", line, re.I)
        require(row and int(row[1] or row[2]) == index, "unreadable, missing or duplicate unit")
        labels.append(int(row[2]))
        words.append(int(row[3], 16))
        printed.append(int(row[4]))
    gr = {"stat_gpc": mask, "status": status, "labels_derived_from_mask": labels,
          "gr_topo_word": int(topo[1], 16), "printed_group_count": int(topo[2]),
          "units_words": words, "printed_tpc_counts": printed, "printed_gr_sum": int(total[1]),
          "readable": int(total[2]), "reported_groups": int(total[3]), "printed_status_sum": int(total[4])}
    validate(gr)
    return gr


def low5(word):
    require(type(word) is int and 0 <= word < 0xffffffff and word >> 16 != 0xbadf,
            "invalid GR word")
    return word & 31


def logical(mask, status):
    require(len(status) == 12 and all(type(w) is int and 0 <= w < 64 for w in status),
            "invalid STATUS vector")
    return [6 - status[i].bit_count() for i in active(mask)]


def validate(gr):
    groups = active(gr["stat_gpc"])
    counts = [low5(w) for w in gr["units_words"]]
    require(gr["labels_derived_from_mask"] == groups, "mask-derived labels disagree")
    require(0 < len(groups) == len(counts) == gr["printed_group_count"] == low5(gr["gr_topo_word"])
            == gr["readable"] == gr["reported_groups"], "group count mismatch")
    require(all(1 <= n <= 6 for n in counts), "invalid per-unit count")
    require(counts == gr["printed_tpc_counts"] == logical(gr["stat_gpc"], gr["status"]),
            "per-unit mismatch")
    require(sum(counts) == gr["printed_gr_sum"] == gr["printed_status_sum"], "sum mismatch")
    return counts


def gpu(text):
    pci = match(text, r"^GPU 1 PCI: ([0-9a-f]{4}):([0-9a-f]{4}) SUBSYS ([0-9a-f]{8}) BDF ([0-9a-f]{2}:[0-9a-f]{2}\.\d)")
    bios = match(text, r"^GPU 1 VBIOS: ((?:[0-9a-f]{2}\.){4}[0-9a-f]{2})\b")
    driver = match(text, r"^GPU 1 driver: [\d.]+ \((\d+\.\d+)\)")
    return {"pci": (pci[1] + ":" + pci[2]).lower(), "subsys": pci[3].upper(),
            "bdf": pci[4].lower(), "vbios": bios[1].lower(), "driver": driver[1]}


def timestamp(value):
    # Windows may report seven fractional digits. Compare local clock values to seconds.
    return datetime.fromisoformat(value).replace(tzinfo=None, microsecond=0)


def identity(record, device, count):
    cuda, api, nvml = [single(record[k]) for k in ("CUDA", "NVAPI", "NVML")]
    ids = api["pci_ids"]
    nvcores = nvml["nvmlDeviceGetNumGpuCores"]
    require(api["arch_rc"] == api["core_count"]["rc"] == ids["rc"] == nvcores["rc"] == 0,
            "failed historical GPU query")
    require(cuda["pci"] == "0000:" + device["bdf"] and api["die"] == "AD102"
            and api["arch_v2"][1:] == ["0x190", "0x2", "0xa1"]
            and ids["ids"] == ["0x268910de", "0x41621458", "0xa1", "0x2689"], "historical identity")
    require(cuda["multiprocessor_count"] == 2 * count
            and api["core_count"]["count"] == nvcores["gpu_cores"] == 256 * count, "historical totals")
    return timestamp(record["time"])


def report(snapshot):
    gr = snapshot["gr"]
    counts = validate(gr)
    matches = {}
    for name in ("local-history", "screenshot"):
        payload = (ROOT / "experiments" / (name + ".json")).read_bytes()
        fixture = json.loads(payload)
        block = single(fixture["blocks"])
        r = block["raw"]
        mask = r["STAT_GPC"]
        require(fixture["consistent"] and mask == r["OPT_GPC_DISABLE"], "inconsistent matrix")
        expected = logical(mask, r["STATUS"])
        matches[name] = {"sha256": digest(payload), "stat_gpc": hex(mask), "active_gpc": active(mask),
                         "dense_tpc": expected, "same_dense_counts": expected == counts,
                         "same_mask_and_status": (mask, r["STATUS"]) == (gr["stat_gpc"], gr["status"])}
    require(matches["local-history"]["same_mask_and_status"], "log and matrix disagree")
    return {"scope": "Historical evidence. Dense labels depend on the STATUS mask. No live register data.",
            "snapshot": snapshot, "decoded_tpc": counts, "total_tpc": sum(counts),
            "expected_sm": sum(counts)*2, "comparisons": matches,
            "layouts_matching_dense_counts": sum(v["same_dense_counts"] for v in matches.values())}


if __name__ == "__main__":
    saved = json.loads(OUT.read_bytes())
    require(report(saved["snapshot"]) == saved, "replay differs from report")
    print("GR replay passed")
