"""Offline CPU replay of the 5 + 5 + 13 archived matrix output digests.

The CPU recomputes each distinct input once, then checks every recorded CPU and GPU
digest. SM coverage and error counts are archived observations. They cannot be
reconstructed from result digests. No device APIs or benchmark modules are used.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments/matrix-digests.json"
TILES = 8192
SM = 66
MATRIX = (1229, 1729, 2718, 5772, 6601)
SEEDS = {"matrix": MATRIX, "matrix_repeat": MATRIX,
         "repeatability": tuple(1229 + 997 * i for i in range(13))}
HASHES = ("cpu_sha256", "gpu_sha256")
FIELDS = ("seed", "tiles", *HASHES, "errors", "sm_count", "index_errors")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "duplicate key")
    return result


def read(data):
    return json.loads(data, object_pairs_hook=unique)


def reference(seed, tiles):
    """Reproduce the input stream, independently contract K in signed int64."""
    rng = np.random.Generator(np.random.PCG64(seed))
    left = rng.integers(-7, 8, (tiles, 16, 16), dtype=np.int32)
    right = rng.integers(-7, 8, (tiles, 16, 8), dtype=np.int32)
    # The archived CPU used int32 matrix multiplication. Each exact dot product
    # is bounded by 16 * 7 * 7 = 784, so conversion to float32 loses no bits.
    result = np.einsum("bik,bkj->bij", left, right, dtype=np.int64, optimize=False)
    return hashlib.sha256(result.astype("<f4").tobytes(order="C")).hexdigest()


def validate(data):
    require(isinstance(data, dict) and set(data) == set(SEEDS), "invalid series")
    for series, seeds in SEEDS.items():
        rows = data[series]
        require(isinstance(rows, list) and len(rows) == len(seeds), "partial series")
        for row, seed in zip(rows, seeds):
            require(isinstance(row, dict) and set(row) == set(FIELDS), "unexpected fields")
            expected = dict(seed=seed, tiles=TILES, sm_count=SM, errors=0, index_errors=0)
            require(all(type(row[k]) is int and row[k] == v for k, v in expected.items()),
                    "seed, dimensions, error count or coverage mismatch")
            require(all(isinstance(row[k], str) and re.fullmatch("[0-9a-f]{64}", row[k])
                        for k in HASHES), "invalid output digest")


def replay(data):
    validate(data)
    cache = {}
    for series, rows in data.items():
        for i, row in enumerate(rows):
            key = row["seed"], row["tiles"]
            if key not in cache:
                cache[key] = reference(*key)
            for name in HASHES:
                require(cache[key] == row[name], f"{series} row {i} {name} mismatch")
    rounds = sum(map(len, data.values()))
    return dict(rounds=rounds, distinct_inputs=len(cache), checked_output_digests=2*rounds,
                recorded_scalars=rounds*TILES*128, unique_input_scalars=len(cache)*TILES*128)


def project(raw, series):
    """Build new whitelisted records. Avoid copying raw metadata even temporarily."""
    require(raw.get("ok") is True and "error" not in raw, "unsuccessful archive")
    repeat = series == "repeatability"
    if repeat:
        require(raw["threads"] == 128 and raw["blocks"] == 2048, "unexpected launch size")
    rows = []
    for i, case in enumerate(raw["cases"]):
        require(case["scalars"] == TILES * 128, "partial matrix")
        ids = case["sm_ids" if repeat else "sm"]
        require(isinstance(ids, list) and len(ids) == SM
                and all(type(s) is int and 0 <= s < 0xffffffff for s in ids)
                and sorted(set(ids)) == ids, "incomplete SM coverage")
        if repeat:
            counts = case["sm_samples"]
            require(case.get("ok") is True and "error" not in case
                    and case["launches"] == 1 and case["index"] == i
                    and case["indices"] == TILES * 32 and case["sm_count"] == len(ids)
                    and isinstance(counts, list) and len(counts) == len(ids)
                    and all(type(n) is int and n > 0 for n in counts)
                    and sum(counts) == case["indices"], "inconsistent repeatability case")
            tiles = case["indices"] // 32
        else:
            tiles = case["tiles"]
        rows.append(dict(seed=case["seed"], tiles=tiles, cpu_sha256=case["cpu_sha256"],
                         gpu_sha256=case["gpu_sha256"], errors=case["errors"],
                         sm_count=len(ids), index_errors=case["index_errors"]))
    return rows


def from_local():
    runs = ROOT / "benchmarks/runs"
    output, seen = {}, set()
    for series, prefix in (("matrix", "benchmarks/runs/matrix"), ("matrix_repeat", "dumps/cycle")):
        manifest = read((ROOT / "experiments" / (series.replace("_", "-") + ".json")).read_bytes())
        names = [name for name in manifest["files"]
                 if re.fullmatch(prefix + r"-[0-9-]+/matrix\.json", name)]
        require(len(names) == 1, "ambiguous matrix archive")
        path = ROOT / names[0]
        require(path == path.resolve() and path not in seen, "unexpected or repeated source")
        seen.add(path)
        source = path.read_bytes()
        require(hashlib.sha256(source).hexdigest() == manifest["files"][names[0]], "archive changed")
        output[series] = project(read(source), series)
        require([r["cpu_sha256"] for r in output[series]] == manifest["summary"]["hashes"],
                "summary and archive disagree")
    choices = list(runs.glob("repeatability-*/repeatability.json"))
    require(len(choices) == 1 and choices[0] == choices[0].resolve(), "ambiguous repeatability archive")
    output["repeatability"] = project(read(choices[0].read_bytes()), "repeatability")
    validate(output)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--record", action="store_true", help="Create the public extract once from local logs")
    group.add_argument("--check", action="store_true", help="Replay the public extract (default)")
    parser.add_argument("--local", action="store_true", help="Additionally verify against private local logs")
    args = parser.parse_args(argv)
    try:
        if args.record:
            require(not OUT.exists(), "record exists")
            data = from_local()
            totals = replay(data)
            encoded = (json.dumps(data, indent=2) + "\n").encode()
            with OUT.open("xb") as f:
                f.write(encoded)
        else:
            data = read(OUT.read_bytes())
            totals = replay(data)
            if args.local:
                require(from_local() == data, "archive comparison failed")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        # Log contents and OS error messages can contain identifying details.
        print("FAIL. Check archive selection, coverage, sequence, output digests and record mode.",
              file=sys.stderr)
        return 1
    print("CPU replay OK", json.dumps(totals))
    return 0


if __name__ == "__main__":
    sys.exit(main())
