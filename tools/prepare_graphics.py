"""Verify local pinned build inputs. Optional --fetch retrieves only missing SDK files."""
import argparse, hashlib, io, json, os, subprocess, urllib.request, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DL=ROOT/'references/downloads'
PKG='https://api.nuget.org/v3-flatcontainer/microsoft.direct3d.d3d12/1.614.1/microsoft.direct3d.d3d12.1.614.1.nupkg'
PIN='9880aa91602dd51dd6cf7911a2bca7a2323513b15338573cde014b3356eeaff2'
CORE='8a23d826b25b4329522ff451cb52b7f2b34d7f2913cfeb878371ce8bd765fe2d'
def verify(data,sha):
    if hashlib.sha256(data).hexdigest()!=sha.lower(): raise ValueError('SHA-256 mismatch')
    return data
def save(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open('xb') as f: f.write(data)
def get(path,url,sha,fetch):
    if not path.exists() and fetch:
        with urllib.request.urlopen(url,timeout=90) as r:
            if not r.url.startswith('https://'): raise ValueError('invalid transport')
            save(path,verify(r.read(55000001),sha))
    return verify(path.read_bytes(),sha)
def check_signatures():
    ps=r"""
    $ErrorActionPreference='Stop'
    [Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
    $files=@('nvapi64.dll','nvml.dll','nvcuda.dll','vulkan-1.dll','d3d12.dll','D3D12Core.dll','dxgi.dll','nvidia-smi.exe') |
      ForEach-Object { Join-Path ([Environment]::SystemDirectory) $_ }
    $files+=@((Resolve-Path 'build/D3D12/D3D12Core.dll').Path)
    $files | ForEach-Object {
      $sig=Get-AuthenticodeSignature -LiteralPath $_
      if ($sig.Status -ne 'Valid') {throw 'invalid signature'}
      $signer=$sig.SignerCertificate.GetNameInfo([System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName,$false)
      $name=Split-Path -Leaf $_
      if ($_.StartsWith([Environment]::SystemDirectory)) {$scope='system'} else {$scope='app'}
      [ordered]@{file=$name;scope=$scope;signer=$signer;status=$sig.Status.ToString();version=(Get-Item -LiteralPath $_).VersionInfo.FileVersion;sha256=(Get-FileHash -LiteralPath $_).Hash}
    } | ConvertTo-Json -Compress
    """
    shell=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    env={k:v for k,v in os.environ.items() if k.upper()!='PSMODULEPATH'}
    env['PSModulePath']=str(shell.parent/'Modules')
    records=json.loads(subprocess.check_output([str(shell),'-NoProfile','-NonInteractive','-Command',ps],cwd=ROOT,timeout=90,env=env))
    if len(records)!=9 or records[-1]['sha256'].lower()!=CORE or records[-1]['signer']!='Microsoft Corporation':
        raise ValueError('signature evidence mismatch')
    return records
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fetch',action='store_true')
    args=ap.parse_args()
    for row in json.loads((ROOT/'references/vulkan-headers.json').read_bytes()):
        name=Path(row['file']).name
        if name not in ('vulkan_core.h','vk_platform.h'): raise ValueError('unexpected filename')
        url='https://raw.githubusercontent.com/KhronosGroup/Vulkan-Headers/1dace16d8044758d32736eb59802d171970e9448/include/vulkan/'+name
        get(DL/'vk-headers'/name,url,row['sha256'],args.fetch)
    pkg=get(DL/'d3d12-1.614.1.nupkg',PKG,PIN,args.fetch)
    dest=ROOT/'build/D3D12/D3D12Core.dll'
    if not dest.is_file() and args.fetch:
        with zipfile.ZipFile(io.BytesIO(pkg)) as z:
            member=z.getinfo('build/native/bin/x64/D3D12Core.dll')
            if member.file_size!=3328032: raise ValueError('unexpected core size')
            save(dest,verify(z.read(member),CORE))
    verify(dest.read_bytes(),CORE)
    print(json.dumps(dict(package=PKG,sha256=PIN,signatures=check_signatures()),indent=2))
if __name__=='__main__': main()
