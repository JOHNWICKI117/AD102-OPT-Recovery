"""Stage pinned NVIDIA CUDA headers and the official user-mode tracing library in the project."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DL = ROOT / "references/downloads"
SDK = DL / "cuda-13.5.76"
BASE = "https://files.pythonhosted.org/packages/"
WHEELS = {
    "97/db/bc63264d481b7e4c61efd44a26ef2a719e058f7b26b30fece6462de4b936/nvidia_cuda_crt-13.5.79-py3-none-win_amd64.whl":
        "15ad3405784bd9aa7bd29cffc043a50de6a10da70c82018007ed703f5b8dce1f",
    "37/8c/a1a67a5279c74ee8c81645b7525f20fe9a7470015d5af6c6a0146a9b6977/nvidia_cuda_runtime-13.5.76-py3-none-win_amd64.whl":
        "424d690b162ede9cfca058fb9f48a195d34cd67a424040a75fceb467b5caf9c8",
    "82/9d/782e9fd329a9ed316d9faef1c4973ac18508276503d4cc3bdbcf2312994c/nvidia_cuda_cupti-13.5.76-py3-none-win_amd64.whl":
        "60046deb1175d73b3cb27c4d8101afd34755ad32693180188552d85b86000356"
}

def sha(b):
    return hashlib.sha256(b).hexdigest()

def save(p, content):
    if p.exists():
        if p.read_bytes()!=content:
            raise ValueError("Existing package file differs: "+p.name)
    else:
        p.parent.mkdir(exist_ok=True,parents=True)
        with p.open("xb") as f:
            f.write(content)

def stage(fetch=False):
    paths={}
    for name, pin in WHEELS.items():
        file = DL / Path(name).name
        if fetch and not file.exists():
            with urlopen(BASE+name,timeout=35) as src:
                content = src.read(12000000)
            if sha(content)!=pin:
                raise ValueError("unexpected download")
            save(file,content)
        package = file.read_bytes()
        if sha(package)!=pin:
            raise ValueError("package integrity error")
        with ZipFile(BytesIO(package)) as z:
            for member in z.namelist():
                rel=member.removeprefix("nvidia/cu13/")
                if rel==member: continue
                if not ((rel.startswith("include/") and rel.endswith((".h",".hpp",".inc"))) or
                        rel in {"lib/x64/cuda.lib","bin/x86_64/cupti64_13.dll"}):
                    continue
                p=SDK/PurePosixPath(rel)
                if not p.resolve().is_relative_to(SDK.resolve()):
                    raise ValueError("invalid package path")
                data=z.read(member)
                save(p,data)
                paths[rel]=sha(data)
    return {k:paths[k] for k in ("include/cuda.h","include/cupti_activity.h","lib/x64/cuda.lib","bin/x86_64/cupti64_13.dll")}

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fetch",action="store_true",help="Fetch missing packages once. No system installation.")
    print(json.dumps(stage(ap.parse_args().fetch),indent=2))
