"""Collect one bounded, process-local SM partition run on a selected 2689 board."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
from build_green import build, ROOT, digest
from consensus import normalize, api_calls
from green_sdk import SDK
from replay_green import MODES, collect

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

def prepare(bound=False):
    exe,record=build(bound)
    check_signatures()
    require(not list(exe.parent.glob('*.dll')),'unexpected app-local driver')
    require(digest(SDK/'bin/x86_64/cupti64_13.dll')==record['headers']['bin/x86_64/cupti64_13.dll'],'tracer changed')
    return exe,record

def check_device(observed,expected):
    require(expected in (66,68) and observed['cuda_sm']==expected and observed['cuda_cc']==[8,9],
            'expected SM count or compute capability not present')
    require(observed['nvml_core_rc']==0 and observed['nvml_core_count'] in (8448,8704),'unexpected NVML observation')

def capture(mode,bdf,expected,compiled,binding):
    exe,record=compiled
    live,identity,luid=api_calls(bdf)
    require((live,identity,luid)==binding,'device binding changed between runs')
    check_device(live,expected)
    pre=monitor(bdf)
    print("before",pre,flush=True)
    require(0<pre['temp_c']<65 and 0<=pre['busy_pct']<50 and pre['free_mib']>=1024,
            'busy, low memory or temperature stop')
    folder=ROOT/'dumps'/datetime.now().strftime('green-%Y%m%d-%H%M%S-%f')
    folder.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ)
    env.update(PATH=str(SYS),CUDA_MODULE_LOADING="LAZY")
    require(digest(exe)==record['exe_sha256'],"probe changed")
    args=[str(exe),mode,bdf,str(expected)]
    arithmetic=mode in ('math','precision')
    if arithmetic:
        sys.path.insert(0,str(ROOT))
        from benchmarks.partition_math import reference_data
        with (folder/'input.bin').open('xb') as file:
            for part in range(expected//2):
                data,_,_=reference_data(part,mode)
                require(data.shape==(256,32,8) and data.dtype.str=='<u4','input layout mismatch')
                file.write(data.tobytes())
        args.append(folder.relative_to(ROOT).as_posix())
    proc=subprocess.run(args,capture_output=True,timeout=22,env=env,cwd=ROOT)
    (folder/'output.jsonl').write_bytes(proc.stdout)
    (folder/'stderr.txt').write_bytes(proc.stderr)
    print(folder,proc.returncode,proc.stderr.decode(errors="replace")[:290])
    post=monitor(bdf)
    print("after",post)
    after,token,luid2=api_calls(bdf)
    meta=dict(before=pre,after=post,build=record,mode=mode,output_sha256=digest(folder/'output.jsonl'),
              same_adapter=(after,token,luid2)==binding and pre['driver']==post['driver'],
              rc=proc.returncode)
    if arithmetic and proc.returncode==0:
        meta['io_sha256']={name:digest(folder/name) for name in ('input.bin','output.bin')}
    (folder/'meta.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8')
    require(proc.returncode==0 and meta['same_adapter'] and 0<post['temp_c']<65,"run incomplete")
    rows=[json.loads(line) for line in proc.stdout.splitlines()]
    for row in rows[:4]: print(row)
    jobs=[row for row in rows if 'partition' in row and row['partition']>=0]
    trace=[row for row in rows if 'activity' in row]
    print('jobs',len(jobs),'traces',len(trace))
    if trace: print(rows[-1])
    if arithmetic:
        from replay_partition_math import from_capture, replay, save
        evidence=from_capture(folder)
        print('Reconstructed',replay(evidence))
        save(evidence,folder/(mode+'.json'))
    return folder

def run(mode,bdf,expected):
    bdf=normalize(bdf)
    compiled=prepare(mode=='bound')
    binding=api_calls(bdf)
    check_device(binding[0],expected)
    if mode!='suite':
        return capture(mode,bdf,expected,compiled,binding)
    folders=[capture(s,bdf,expected,compiled,binding) for s in MODES]
    data=collect(folders)
    count=data['summary']['sm_count']
    cores=binding[0]['nvml_core_count']
    data['suite']=dict(sm_attribute=expected,reported_cores=cores,
                       core_count_agrees=cores==count*128,
                       cuda_nvml_identity_and_cuda_luid_stable=True,
                       same_physical_board_across_suites=None)
    dest=folders[0]/'suite.json'
    with dest.open('x',encoding='utf-8',newline='\n') as f:
        json.dump(data,f,indent=2)
        f.write('\n')
    print(dest)
    print('Observed',count,'scheduled SMs. NVML core count agrees:',cores==count*128)
    return dest

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('info','suite','math','precision','bound',*MODES))
    parser.add_argument('bdf')
    parser.add_argument('--expect-sm',type=int,choices=(66,68),default=66,
                        help='required device observation, never configures the GPU')
    args=parser.parse_args()
    run(args.mode,args.bdf,args.expect_sm)
