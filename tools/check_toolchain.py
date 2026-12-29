"""Local Windows compiler inventory and independent AD102 count cross-check."""
from __future__ import annotations

import datetime
import hashlib
import json
import locale
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
PF86 = Path(os.environ["ProgramFiles(x86)"])
SOURCE = ROOT / "tools/count_ad102.c"
SAMPLE = ROOT / "experiments/screenshot.txt"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*command, cwd=ROOT, env=None):
    p = subprocess.run([str(x) for x in command], cwd=cwd, env=env, timeout=90,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        output = p.stdout.decode("utf-8-sig")
    except UnicodeDecodeError:
        output = p.stdout.decode(locale.getpreferredencoding(False), "replace")
    return p.returncode, output.strip()


def latest(directory, marker):
    versions = [v for v in directory.iterdir() if re.fullmatch(r"\d+(\.\d+)+", v.name)
                and (v / marker).is_file()]
    if not versions:
        raise FileNotFoundError(f"Missing {marker} under {directory}")
    return max(versions, key=lambda v: tuple(map(int, v.name.split("."))))


def tool_info(path, *args, result=None):
    if not path or not Path(path).is_file():
        return {"available": False}
    path = Path(path)
    code, info = run(path, *args) if result is None else result
    version = next((line for line in info.splitlines() if re.search(r"\d+\.\d+", line)), "")
    return {"available": True, "file": path.name, "sha256": digest(path),
            "version_line": version.strip(), "version_command_rc": code}


def check(exe):
    text = SAMPLE.read_text(encoding="utf-8-sig")
    groups, = re.findall(r"\bSTAT_GPC=(0x[0-9A-Fa-f]+)\b", text)
    array, = re.findall(r"\bSTATUS=\[([^\]]+)\]", text)
    rows = [word.strip() for word in array.split(",")]
    sm, = re.findall(r"total:\s*\d+/72 TPC active = (\d+)/144 SM", text)
    if len(rows) != 12 or sm != "66":
        raise ValueError("Unexpected screenshot fixture")
    tests = [
        ("screenshot_count", [sm, groups, *rows], 0),
        ("disagree_with_68", ["68", groups, *rows], 1),
        ("full_die_synthetic", ["144", "0x0", *(["0x0"] * 12)], 0),
        ("disabled_group_synthetic", ["132", "0x800", *(["0x0"] * 12)], 0),
        ("unreadable", [sm, groups, "0xbadf5040", *rows[1:]], 2),
        ("seventh_bit", [sm, groups, "0x40", *rows[1:]], 2),
        ("group_width", [sm, "0x1000", *rows], 2),
        ("missing_row", [sm, groups, *rows[:-1]], 2),
    ]
    results = []
    for name, args, expected in tests:
        rc, output = run(exe, *args, cwd=exe.parent)
        results.append({"case": name, "expected_exit": expected, "actual_exit": rc, "output": output})
        if rc != expected:
            raise RuntimeError(f"Unexpected result: {results[-1]}")
    return results


def main():
    vswhere = PF86 / "Microsoft Visual Studio/Installer/vswhere.exe"
    code, vs_path = run(vswhere, "-latest", "-products", "*", "-requires",
                        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property",
                        "installationPath", "-utf8")
    if code or not vs_path:
        raise RuntimeError("MSVC x64 Build Tools not found")
    msvc = latest(Path(vs_path) / "VC/Tools/MSVC", "bin/Hostx64/x64/cl.exe")
    sdk = PF86 / "Windows Kits/10"
    kit = latest(sdk / "Lib", "um/x64/kernel32.lib")
    bin_dir = msvc / "bin/Hostx64/x64"
    rust = Path.home() / ".rustup/toolchains/1.98.1-x86_64-pc-windows-msvc/bin"
    system = Path(os.environ["SystemRoot"]) / "System32"
    info = {
        "python": tool_info(sys.executable, "--version"),
        "git": tool_info(shutil.which("git"), "--version"),
        "msvc": tool_info(bin_dir / "cl.exe"),
        "nvidia-smi": tool_info(system / "nvidia-smi.exe", "--version"),
        "nvcc_on_path": tool_info(shutil.which("nvcc"), "--version"),
    }
    for program in ("rustc", "cargo", "clippy-driver"):
        info[program] = tool_info(rust / (program + ".exe"), "--version")
    libraries = [msvc / "lib/x64", kit / "um/x64", kit / "ucrt/x64"]
    headers = [msvc / "include", sdk / "Include" / kit.name / "ucrt"]
    env = dict(os.environ)
    for name in ("CL", "_CL_", "LINK", "_LINK_"):
        env.pop(name, None)
    env.update(PATH=str(bin_dir) + os.pathsep + str(system), VSLANG="1033",
               LIB=os.pathsep.join(map(str, libraries)), INCLUDE=os.pathsep.join(map(str, headers)))
    flags = ["/nologo", "/c", "/std:c17", "/W4", "/WX", "/analyze", "/MT", "/utf-8"]
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ad102-check-", dir=BUILD) as temp:
        work = Path(temp)
        exe = work / "count_ad102.exe"
        code, output = run(bin_dir / "cl.exe", *flags, SOURCE, cwd=work, env=env)
        if code or not (work / "count_ad102.obj").is_file():
            raise RuntimeError(f"MSVC failed ({code}): {output}")
        steps = [("link", "link.exe", ["count_ad102.obj", "/OUT:count_ad102.exe"]),
                 ("dumpbin", "dumpbin.exe", ["/HEADERS", "count_ad102.exe"])]
        for name, file, args in steps:
            result = run(bin_dir / file, *args, cwd=work, env=env)
            if result[0] or not exe.is_file():
                raise RuntimeError(f"{name} failed: {result}")
            info[name] = tool_info(bin_dir / file, result=result)
        results = check(exe)
        report = {"utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  "windows_sdk": kit.name, "msvc_toolset": msvc.name, "tools": info,
                  "source_sha256": digest(SOURCE), "fixture_sha256": digest(SAMPLE),
                  "checker_sha256": digest(Path(__file__)), "analysis_flags": flags,
                  "build_exit": code, "build_messages": output.replace(str(ROOT), "."),
                  "exe_sha256_for_this_build": digest(exe), "checks": results}
    dest = ROOT / "references/toolchain.json"
    dest.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(results)} checks passed; MSVC {msvc.name}, Windows SDK {kit.name}")
    print(json.dumps(info, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
