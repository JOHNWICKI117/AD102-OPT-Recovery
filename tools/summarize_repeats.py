"""Offline, allowlisted summary of one completed 13-round matrix experiment."""
import argparse
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "benchmarks" / "runs"
OUTPUT = ROOT / "experiments" / "repeatability.json"
CONFIG = dict(interval_s=10.0, count_limit=13, worker_timeout_s=8.0, deadline_s=150.0,
              temp_stop_C=65, utilization_stop_pct=50, blocks=2048, threads=128)
PHASES = ["start", "before_copy", "after_readback"]
INDICES = CONFIG["blocks"] * CONFIG["threads"]
SCALARS = INDICES // 32 * 16 * 8
SM = 66
FIELDS = ("index", "seed", "offset_s", "elapsed_s", "copy_launch_sync_readback_ms",
          "launches", "scalars", "indices", "errors", "index_errors", "sm_count")


def require(value, reason):
    if not value:
        raise ValueError(reason)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate keys")
    return obj


def read_json(data):
    return json.loads(data, object_pairs_hook=unique)


def canonical(value):
    # Also distinguish true, 1 and 1.0, which Python's normal equality conflates.
    return json.dumps(value, sort_keys=True, allow_nan=False)


def integer(value, lower, upper):
    return type(value) is int and lower <= value <= upper


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def summarize(rows):
    """Rebuild all derived fields from the public records, without any local logs."""
    require(type(rows) is list and len(rows) == CONFIG["count_limit"], "incomplete run")
    temps, loads, gaps = [], [], []
    for i, row in enumerate(rows):
        require(set(row) == {*FIELDS, "temp_C", "gpu_pct", "output_words_equal"},
                "unexpected record schema")
        expected = dict(index=i, seed=1229 + 997 * i, launches=1, scalars=SCALARS,
                        indices=INDICES, errors=0, index_errors=0, sm_count=SM)
        require(all(type(row[k]) is int and row[k] == v for k, v in expected.items()),
                "unexpected sequence, counts or result")
        require(row["output_words_equal"] is True, "output word comparison failed")
        offset, duration, transfer = (row[k] for k in ("offset_s", "elapsed_s",
                                                      "copy_launch_sync_readback_ms"))
        require(all(number(x) for x in (offset, duration, transfer))
                and 0 < duration <= CONFIG["worker_timeout_s"]
                and 0 < transfer <= duration * 1000 + 0.051
                and offset + CONFIG["worker_timeout_s"] <= CONFIG["deadline_s"],
                "invalid timing")
        if i == 0:
            require(offset == 0, "first offset")
        else:
            gap = round(offset - rows[i - 1]["offset_s"], 4)
            require(gap >= CONFIG["interval_s"], "early launch")
            gaps.append(gap)
        for key, limit, all_readings in (("temp_C", CONFIG["temp_stop_C"], temps),
                                         ("gpu_pct", CONFIG["utilization_stop_pct"], loads)):
            readings = row[key]
            require(type(readings) is list and len(readings) == len(PHASES)
                    and all(integer(x, 0, limit - 1) for x in readings), "invalid telemetry")
            all_readings.extend(readings)
    totals = {key: sum(row[key] for row in rows) for key in
              ("launches", "scalars", "indices", "errors", "index_errors")}
    totals.update(rounds=len(rows), distinct_seeds=len({row["seed"] for row in rows}),
                  full_sm_count_rounds=sum(row["sm_count"] == SM for row in rows),
                  equal_output_rounds=sum(row["output_words_equal"] for row in rows),
                  first_to_last_start_s=rows[-1]["offset_s"],
                  start_gap_s_range=[min(gaps), max(gaps)], sensor_samples=len(temps),
                  temp_C_range=[min(temps), max(temps)], gpu_pct_range=[min(loads), max(loads)])
    return dict(schema=1, scope="Intermittent matrix checks only. No stability or recovery claim.",
                config=CONFIG, reported_cuda_sm=SM, reported_cores=8448,
                sensor_phases=PHASES, totals=totals, rounds=rows)


def digest(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def from_local(directory):
    report = read_json((directory / "repeatability.json").read_bytes())
    lines = (directory / "samples.jsonl").read_bytes().splitlines()
    rows = [read_json(line) for line in lines]
    require(report["ok"] is True and "error" not in report
            and canonical(report["cases"]) == canonical(rows), "raw logs inconsistent")
    require(canonical({k: report[k] for k in CONFIG}) == canonical(CONFIG), "protocol mismatch")
    require(type(report["pci"]) is str and report["pci"], "missing target")
    public = []
    for row in rows:
        require(row["ok"] is True and "error" not in row and "cleanup_errors" not in row
                and row["uuid_match"] is True and row["pci"] == report["pci"]
                and row["device"] == "268910DE" and canonical(row["cc"]) == "[8, 9]"
                and integer(row["cuda_sm"], SM, SM) and integer(row["nvml_cores"], 8448, 8448),
                "failed round or target mismatch")
        require(digest(row["ptx_sha256"]) and row["ptx_sha256"] == rows[0]["ptx_sha256"],
                "different programs")
        ids, counts = row["sm_ids"], row["sm_samples"]
        require(type(ids) is list and type(counts) is list and len(ids) == len(counts) == SM
                and all(integer(x, 0, 0xfffffffe) for x in ids) and ids == sorted(set(ids))
                and all(integer(x, 1, INDICES) for x in counts) and sum(counts) == INDICES,
                "invalid coverage histogram")
        require(digest(row["cpu_sha256"]) and row["cpu_sha256"] == row["gpu_sha256"],
                "missing or unequal output digests")
        samples = row["samples"]
        require([q["phase"] for q in samples] == PHASES, "sensor phase mismatch")
        clean = {k: row[k] for k in FIELDS}
        clean.update(output_words_equal=True, temp_C=[q["temp_C"] for q in samples],
                     gpu_pct=[q["gpu_pct"] for q in samples])
        public.append(clean)
    return summarize(public)


def select_local(directory):
    if directory:
        return Path(directory)
    choices = list(RUNS.glob("repeatability-*/repeatability.json"))
    require(len(choices) == 1, "expected one archive, specify --local DIR")
    return choices[0].parent


def check_public(doc):
    require(canonical(doc) == canonical(summarize(doc["rounds"])), "public aggregate mismatch")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify public report without writing")
    parser.add_argument("--local", nargs="?", const="", metavar="DIR",
                        help="select raw archive, also compare raw logs when used with --check")
    args = parser.parse_args(argv)
    try:
        if args.check:
            doc = read_json(OUTPUT.read_bytes())
            check_public(doc)
            if args.local is not None:
                require(canonical(doc) == canonical(from_local(select_local(args.local))),
                        "public and local records differ")
        else:
            doc = from_local(select_local(args.local))
            check_public(doc)
            OUTPUT.write_bytes((json.dumps(doc, indent=2, allow_nan=False) + "\n").encode("utf-8"))
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        # Arbitrary error details can contain a path, device identifiers, or local log data.
        print("FAIL. Check archive selection, protocol, records and totals.", file=sys.stderr)
        return 1
    print("OK", canonical(doc["totals"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
