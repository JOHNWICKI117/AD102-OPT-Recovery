"""Verify two project-local NVIDIA tools. Optionally assemble only the project's math PTX."""
import argparse
from collections import Counter
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "13.5.37"
OFFLINE = ROOT / "references/downloads" / ("cuda-offline-" + VERSION)
BASE = "https://developer.download.nvidia.com/compute/cuda/redist/"
MANIFEST = BASE + "redistrib_13.5.0.json"
PLATFORM = "windows-x86_64"
# Archive sizes and SHA-256 from NVIDIA. Member hashes from the verified archives.
PINS = {
    "ptxas.exe": ("cuda_nvcc", 34186683,
                  "daf9ea2304917ea6426be5fbe0e86c34cccc07c4f593cbc9070da54a8f7f4b27",
                  34932336, "e0135badd0251413f9cbeacbb4846d1b1b81f0ecab9ed7352a56da5ad5de3a91"),
    "nvdisasm.exe": ("cuda_nvdisasm", 5469332,
                     "8cc7edd8219882d46eabbd6a686fdf7487fbb9faab4b79398051699ff88fa137",
                     6066800, "c06290172d2d93249abd0850fbac63b9c970ca5153cd864f78154e4fa8734a8c"),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(value, why):
    if not value:
        raise ValueError(why)


def read_url(url, maximum):
    with urlopen(url, timeout=60) as response:
        data = response.read(maximum + 1)
        # NVIDIA may redirect to its regional mirror. The exact path and all pins stay fixed.
        regional = url.replace("developer.download.nvidia.com/", "developer.download.nvidia.cn/")
        require(response.url in (url, regional) and len(data) <= maximum, "unexpected download")
    return data


def member(name, manifest):
    package, size, pin, exe_size, exe_pin = PINS[name]
    spec = manifest[package][PLATFORM]
    stem = f"{package}-{PLATFORM}-{VERSION}-archive"
    rel = f"{package}/{PLATFORM}/{stem}.zip"
    require(spec["sha256"] == pin and int(spec["size"]) == size
            and spec["relative_path"] == rel, "official manifest changed")
    archive = read_url(BASE + rel, size)
    require(len(archive) == size and sha(archive) == pin, "archive digest mismatch")
    with ZipFile(BytesIO(archive)) as z:
        entries = [f for f in z.infolist() if f.filename == f"{stem}/bin/{name}"]
        require(len(entries) == 1 and entries[0].file_size == exe_size, "unexpected tool member")
        blob = z.read(entries[0])
    require(len(blob) == exe_size and sha(blob) == exe_pin, "tool digest mismatch")
    return blob


def save(path, blob):
    if path.exists():
        require(path.is_file() and not path.is_symlink() and path.read_bytes() == blob,
                "existing local file differs: " + path.name)
        return
    with path.open("xb") as f:
        f.write(blob)


def authenticode():
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # Fixed filenames only. Authenticode verification never launches either executable.
    ps = """
$ErrorActionPreference = 'Stop'
$items = foreach ($name in ('ptxas.exe','nvdisasm.exe')) {
    $sig = Get-AuthenticodeSignature -LiteralPath (Join-Path (Get-Location).Path $name)
    [PSCustomObject]@{
        name = $name
        status = $sig.Status.ToString()
        subject = $sig.SignerCertificate.Subject
        timestamped = $null -ne $sig.TimeStamperCertificate
    }
}
$items | ConvertTo-Json -Compress
"""
    # Windows PowerShell 5.1 must use its own inbox modules, even from a PowerShell 7 parent.
    child_env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    result = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command", ps],
                            cwd=OFFLINE, env=child_env, check=True, timeout=60, capture_output=True)
    signatures = {item.pop("name"): item for item in json.loads(result.stdout)}
    require(set(signatures) == set(PINS), "missing Authenticode result")
    for name, sig in signatures.items():
        require(sig["status"] == "Valid" and
                re.search(r"(?:^|,\s*)CN=NVIDIA Corporation(?:,|$)", sig["subject"] or "", re.I),
                "NVIDIA signature not verified for " + name + ": " + sig["status"])
    return signatures


def stage(fetch=False):
    require(os.name == "nt", "Windows Authenticode required")
    require(OFFLINE.resolve().is_relative_to(ROOT), "unexpected local directory")
    manifest = None
    if fetch:
        manifest = json.loads(read_url(MANIFEST, 1024 * 1024))
        OFFLINE.mkdir(parents=True, exist_ok=True)
    verified = {}
    for name, (_, _, pin, size, digest) in PINS.items():
        path = OFFLINE / name
        if fetch and not path.exists():
            save(path, member(name, manifest))
        require(path.is_file() and not path.is_symlink() and path.stat().st_size == size
                and sha(path.read_bytes()) == digest, "missing or modified tool: " + name)
        verified[name] = dict(archive_sha256=pin, sha256=digest, size=size)
    for name, signature in authenticode().items():
        verified[name]["authenticode"] = signature
    return verified


def math_source(precision=False):
    header = (ROOT / "tools/green_math.hpp").read_text(encoding="utf-8")
    legacy = re.findall(r'\bmath_ptx\s*\[\s*\]\s*=\s*R"PTX\((.*?)\)PTX"', header, re.S)
    if legacy:
        require(not precision and len(legacy) == 1, "unexpected legacy kernel")
        source = legacy[0]
    else:
        # Match only the current literal-only C++ builder. Never evaluate the source.
        body = re.search(
            r'make_math_ptx\(bool precision\)\s*\{\s*std::string code=R"PTX\((.*?)\)PTX";'
            r'\s*(?://[^\n]*\n\s*)*if \(precision\)\s*\{\s*code\+=(.*?);\s*\}\s*else\s*'
            r'\{\s*code\+=(.*?);\s*\}\s*code\+=R"PTX\((.*?)\)PTX";\s*return code;\s*\}',
            header, re.S)
        require(body is not None, "math PTX builder changed")
        start, precise, base, end = body.groups()
        branch = precise if precision else base
        require(re.fullmatch(r'(?:"[^"\n]*"\s*)+', branch), "expected literal-only branch")
        source = start + "".join(json.loads(s) for s in re.findall(r'"[^"\n]*"', branch)) + end
    require(".target sm_89" in source and re.findall(r"\.entry\s+(\w+)", source) == ["partition_math"],
            "expected one sm_89 partition_math kernel")
    return source.encode("ascii")


def instructions(text):
    # Retain offsets so that scheduling of both SM ID observations can be audited.
    return re.findall(r"^\s*/\*([0-9a-fA-F]+)\*/\s*(?:@!?P\w+\s+)?([A-Z][A-Z0-9_.]*\s+[^;\n]+);",
                      text, re.M)


def assemble_math(precision=False):
    ptx = math_source(precision)
    report = OFFLINE / ("math-sm89-" + sha(ptx)[:16])
    report.mkdir(exist_ok=True)
    require(report.resolve().parent == OFFLINE.resolve(), "invalid report location")
    with TemporaryDirectory(dir=OFFLINE) as tmp:
        work = Path(tmp)
        (work / "math.ptx").write_bytes(ptx)
        invoked = [
            [str(OFFLINE / "ptxas.exe"), "-arch=sm_89", "-o", "math.cubin", "math.ptx"],
            [str(OFFLINE / "nvdisasm.exe"), "math.cubin"],
        ]
        for cmd in invoked:
            exe = Path(cmd[0])
            require(sha(exe.read_bytes()) == PINS[exe.name][-1], "tool modified")
            run = subprocess.run(cmd, cwd=work, capture_output=True, timeout=45)
            if run.returncode:
                raise ValueError(exe.name + ": " + run.stderr.decode("ascii", "replace")[:400])
        cubin = (work / "math.cubin").read_bytes()
        sass = run.stdout.replace(b"\r\n", b"\n")
    require(cubin.startswith(b"\x7fELF") and b".text.partition_math" in sass,
            "wrong offline output")
    ops = instructions(sass.decode("utf-8"))
    expected = ("HMMA", "HFMA2", "FFMA", "S2R")
    decoded = [(int(addr, 16), op.split()[0].split(".")[0], op.strip()) for addr, op in ops]
    counts = Counter(family for _, family, _ in decoded)
    evidence = [op for _, family, op in decoded if family in expected]
    sm_reads = [pc for pc, family, op in decoded if family == "S2R" and "SR_VIRTUALSMID" in op]
    arithmetic = [pc for pc, family, _ in decoded if family in expected[:3]]
    brackets = (len(sm_reads) == 2 and bool(arithmetic)
                and sm_reads[0] < min(arithmetic) and sm_reads[1] > max(arithmetic))
    for name, content in (("math.ptx", ptx), ("math.cubin", cubin), ("math.sass", sass)):
        save(report / name, content)
    return dict(arch="sm_89", directory=report.relative_to(ROOT).as_posix(),
                ptx_sha256=sha(ptx), cubin_sha256=sha(cubin), sass_sha256=sha(sass),
                counts={name: counts[name] for name in expected}, evidence=evidence,
                virtual_smid_reads=len(sm_reads), smid_offsets=list(map(hex, sm_reads)),
                arithmetic_offsets=list(map(hex, arithmetic)), sm_reads_bracket_arithmetic=brackets,
                scope="Offline ptxas build only. No GPU execution or driver JIT equivalence.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="download missing tools into ignored project storage")
    parser.add_argument("--math", action="store_true", help="assemble and inspect green_math.hpp for sm_89")
    parser.add_argument("--precision", action="store_true", help="inspect the precision branch")
    args = parser.parse_args()
    result = {"verified": stage(args.fetch)}
    if args.math or args.precision:
        result["math"] = assemble_math(args.precision)
    print(json.dumps(result, indent=2))
    if "math" in result and not all(result["math"]["counts"].values()):
        raise SystemExit("Expected SASS family absent. Review the static evidence.")


if __name__ == "__main__":
    main()
