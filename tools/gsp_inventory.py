"""Windows-only read-only GSP inventory. No driver calls beyond nvidia-smi queries."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess

# Strictly limited to public topology terminology, with no firmware contents saved.
TERMS = (b"floorsweep", b"tpcMask", b"gpcMask", b"globalSmOrder",
         b"OPT_TPC", b"OPT_GPC", b"resense", b"fuse_shadow")
PATTERN = re.compile(r"(gsp|ucodes)_[a-z0-9_-]+\.bin$", re.I)


def driver_directory(system_root: Path) -> Path:
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                        r"SYSTEM\CurrentControlSet\Services\nvlddmkm",
                        access=winreg.KEY_READ) as key:
        raw = winreg.QueryValueEx(key, "ImagePath")[0].strip('"')
    if raw.lower().startswith("\\systemroot\\"):
        path = system_root / raw[len("\\systemroot\\"):]
    else:
        path = Path(os.path.expandvars(raw.removeprefix("\\??\\")))
    store = (system_root / "System32/DriverStore/FileRepository").resolve(strict=True)
    path = path.resolve(strict=True)
    if (path.name.lower() != "nvlddmkm.sys" or path.parent.parent != store
            or not path.parent.name.lower().startswith("nv")):
        raise ValueError("nvlddmkm path outside expected NVIDIA DriverStore package")
    return path.parent


def elf_metadata(data: bytes) -> dict:
    """Validate the outer ELF header and record section names, sizes and package version."""
    if not data.startswith(b"\x7fELF"):
        return {"format": "not ELF at offset zero", "magic4": data[:4].hex()}
    if len(data) < 64 or data[4] not in (1, 2) or data[5] not in (1, 2):
        return {"format": "ELF", "error": "invalid or unsupported header"}
    bits = 32 if data[4] == 1 else 64
    order = "<" if data[5] == 1 else ">"
    header = order + ("HHIIIIIHHHHHH" if bits == 32 else "HHIQQQIHHHHHH")
    section = order + ("IIIIIIIIII" if bits == 32 else "IIQQQQIIQQ")
    fields = struct.unpack_from(header, data, 16)
    table = fields[5]
    stride, count, names_idx = fields[10:]
    result = {"format": f"ELF{bits}", "endianness": "little" if order == "<" else "big",
              "e_machine": fields[1], "e_type": fields[0], "section_count": count}
    if (count == 0 or count > 4096 or names_idx >= count or not names_idx or
            stride < struct.calcsize(section) or table + stride * count > len(data)):
        result["note"] = "section table absent, unsupported or invalid"
        return result
    rows = [struct.unpack_from(section, data, table + stride * i) for i in range(count)]
    start, size = rows[names_idx][4:6]
    if rows[names_idx][1] != 3 or start + size > len(data):
        result["error"] = "invalid section-name table"
        return result
    names = data[start:start + size]
    sections = []
    for row in rows:
        index = row[0]
        end = names.find(b"\x00", index, index + 128)
        if end < 0 or (row[1] != 8 and row[4] + row[5] > len(data)):
            result["error"] = "invalid section extent or name"
            return result
        name = names[index:end].decode("ascii", "replace")
        sections.append({"name": name, "size_bytes": row[5]})
        if name == ".fwversion" and row[1] != 8 and 0 < row[5] < 64:
            value = data[row[4]:row[4]+row[5]]
            if re.fullmatch(rb"[0-9A-Za-z._-]+\x00", value):
                result["package_fwversion"] = value[:-1].decode("ascii")
    result["sections"] = sections
    return result


def inspect_package(directory: Path) -> list[dict]:
    files = []
    for f in sorted(directory.iterdir()):
        if not (f.name.lower() == "nvlddmkm.sys" or f.suffix.lower() == ".inf"
                or PATTERN.fullmatch(f.name)):
            continue
        if f.is_symlink() or f.resolve().parent != directory or not f.is_file():
            raise ValueError("unexpected file in driver package")
        with f.open("rb") as fp:
            digest = hashlib.file_digest(fp, "sha256").hexdigest()
        item = {"filename": f.name, "bytes": f.stat().st_size, "sha256": digest}
        if f.suffix.lower() == ".bin":
            data = f.read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise RuntimeError("firmware file changed while reading")
            item.update(elf_metadata(data))
            if f.name.lower().startswith("gsp_"):
                raw = data.lower()
                item["ascii_case_insensitive_counts"] = {
                    term.decode(): raw.count(term.lower()) for term in TERMS}
            del data
        files.append(item)
    return files


def smi_state(system_root: Path) -> dict:
    """Use only standard read queries. Retain no GPU UUID, system ID or serial."""
    smi = system_root / "System32/nvidia-smi.exe"

    def read(*args):
        result = subprocess.run([str(smi), *args], capture_output=True, timeout=20, check=True)
        return result.stdout

    # Some Windows driver versions emit malformed XML in unrelated fields.
    # Only read the fixed, ASCII tags we need in each device block.
    xml = read("-q", "-x")

    def field(blob, tag):
        match = re.search(rb"<" + tag + rb">([^<>]+)</" + tag + rb">", blob)
        return match[1].decode("ascii", "replace") if match else None

    devices = []
    for pci, block in re.findall(rb'<gpu id="([0-9A-Fa-f:.]+)">(.*?)</gpu>', xml, re.S):
        devices.append({"pci": pci.decode(), "gpu": field(block, b"product_name"),
                        "gsp_firmware_version": field(block, b"gsp_firmware_version")})
    if not devices:
        raise ValueError("No complete GPU blocks in nvidia-smi output")
    response = {"driver_version": field(xml, b"driver_version"), "gpus": devices}
    try:
        rows = read("--query-gpu=pci.bus_id,gsp.mode.current,gsp.mode.default",
                    "--format=csv,noheader").decode("utf-8", "replace")
        response["mode"] = [dict(pci=pci, current=cur, default=dflt)
                            for pci, cur, dflt in csv.reader(io.StringIO(rows), skipinitialspace=True)]
    except (subprocess.SubprocessError, ValueError) as exc:
        response["mode_error"] = type(exc).__name__
    return response


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true", help="create references/gsp-<UTC>.json")
    args = parser.parse_args()
    now = dt.datetime.now(dt.timezone.utc)
    root = Path(os.environ["SystemRoot"])
    package = driver_directory(root)
    report = {"utc": now.isoformat(), "driver_store_package": package.name,
              "nvidia_smi": smi_state(root), "files": inspect_package(package),
              "scope": "Configured driver files only. Loaded firmware not inferred."}
    encoded = json.dumps(report, indent=2, ensure_ascii=True) + "\n"
    if args.save:
        out = Path(__file__).resolve().parents[1] / "references" / now.strftime("gsp-%Y%m%dT%H%M%S%fZ.json")
        with out.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(encoded)
        print(out.name)
    else:
        print(encoded, end="")


if __name__ == "__main__":
    main()
