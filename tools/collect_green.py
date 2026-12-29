"""Collect one bounded, process-local SM partition run on a selected 2689 board."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
from build_green import build, ROOT, digest
from consensus import normalize, api_calls
from green_sdk import SDK

SYS=Path(os.environ['SystemRoot'])/'System32'

def require(test, why):
    if not test:
        raise RuntimeError(why)

def monitor(bdf):
    fields="pci.device_id,temperature.gpu,utilization.gpu,memory.free,driver_version"
    line=subprocess.check_output([str(SYS/'nvidia-smi.exe'),'-i',bdf,'--query-gpu='+fields,
                                  '--format=csv,noheader,nounits'],timeout=12,text=True)
    dev,temp,busy,free,driver=map(str.strip,line.split(','))
    require(dev.lower()=='0x268910de',"requires AD102 2689")
    return dict(device=dev,driver=driver,temp_c=float(temp),busy_pct=int(busy),free_mib=int(free))

def check_signatures():
    cmd=r'''
    $ErrorActionPreference="Stop"
    $env:PSModulePath=Join-Path $PSHOME 'Modules'
    Import-Module Microsoft.PowerShell.Security -ErrorAction Stop
    foreach ($item in @("$env:SystemRoot\System32\nvcuda.dll","$env:SystemRoot\System32\nvml.dll",
        "$env:SystemRoot\System32\nvidia-smi.exe",'references/downloads/cuda-13.5.76/bin/x86_64/cupti64_13.dll')) {
        $s=Get-AuthenticodeSignature -LiteralPath $item
        if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch '^CN=(NVIDIA Corporation|Microsoft Windows Hardware Compatibility Publisher|Microsoft Corporation),') {throw "signature error"}
    }
    '''
    subprocess.run([str(SYS/'WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-NonInteractive',
                    '-Command',cmd],cwd=ROOT,check=True,timeout=60)

def capture(mode,bdf):
    bdf=normalize(bdf)
    exe,record=build()
    check_signatures()
    require(not list(exe.parent.glob('*.dll')),'unexpected app-local driver')
    require(digest(SDK/'bin/x86_64/cupti64_13.dll')==record['headers']['bin/x86_64/cupti64_13.dll'],'tracer changed')
    live,identity,_=api_calls(bdf)
    require(live['cuda_sm']==66 and live['cuda_cc']==[8,9] and live['nvml_core_count']==8448,'baseline required')
    pre=monitor(bdf)
    print("before",pre,flush=True)
    require(0<pre['temp_c']<65 and 0<=pre['busy_pct']<50 and pre['free_mib']>=1024,
            'busy, low memory or temperature stop')
    folder=ROOT/'dumps'/datetime.now().strftime('green-%Y%m%d-%H%M%S-%f')
    folder.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ)
    env.update(PATH=str(SYS),CUDA_MODULE_LOADING="LAZY")
    require(digest(exe)==record['exe_sha256'],"probe changed")
    proc=subprocess.run([str(exe),mode,bdf],capture_output=True,timeout=22,env=env,cwd=ROOT)
    (folder/'output.jsonl').write_bytes(proc.stdout)
    (folder/'stderr.txt').write_bytes(proc.stderr)
    print(folder,proc.returncode,proc.stderr.decode(errors="replace")[:290])
    post=monitor(bdf)
    print("after",post)
    after,token,_=api_calls(bdf)
    meta=dict(before=pre,after=post,build=record,mode=mode,output_sha256=digest(folder/'output.jsonl'),
              same_adapter=token==identity and live==after and pre['driver']==post['driver'],
              rc=proc.returncode)
    (folder/'meta.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8')
    require(proc.returncode==0 and meta['same_adapter'] and 0<post['temp_c']<65,"run incomplete")
    rows=[json.loads(line) for line in proc.stdout.splitlines()]
    for row in rows[:4]: print(row)
    jobs=[row for row in rows if 'partition' in row and row['partition']>=0]
    trace=[row for row in rows if 'activity' in row]
    print('jobs',len(jobs),jobs[:2],'traces',len(trace),trace[:2])
    if trace: print(rows[-1])
    return folder

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('info','plain','trace','reverse','pooled'))
    parser.add_argument('bdf')
    args=parser.parse_args()
    capture(args.mode,args.bdf)
