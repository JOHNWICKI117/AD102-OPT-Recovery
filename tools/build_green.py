"""Compile the user-mode CUDA diagnostic against the pinned Windows SDKs."""
import json
import os
from pathlib import Path
from check_toolchain import ROOT, BUILD, PF86, digest, run, latest
from green_sdk import stage, SDK

def build():
    hashes=stage()
    vswhere=PF86/'Microsoft Visual Studio/Installer/vswhere.exe'
    rc,s=run(vswhere,'-latest','-products','*','-requires','Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-property','installationPath','-utf8')
    if rc or not s:
        raise RuntimeError('MSVC x64 required')
    vc=latest(Path(s)/'VC/Tools/MSVC','bin/Hostx64/x64/cl.exe')
    kit=PF86/'Windows Kits/10'
    lib=latest(kit/'Lib','um/x64/kernel32.lib')
    inc=kit/'Include'/lib.name
    compiler=vc/'bin/Hostx64/x64'
    env=dict(os.environ)
    for key in ('CL','_CL_','LINK','_LINK_'):
        env.pop(key,None)
    env.update(PATH=str(compiler)+os.pathsep+str(Path(os.environ['SystemRoot'])/'System32'),
               VSLANG='1033',LIB=os.pathsep.join(map(str,[vc/'lib/x64',lib/'um/x64',lib/'ucrt/x64',SDK/'lib/x64'])),
               INCLUDE=os.pathsep.join(map(str,[vc/'include',inc/'ucrt',inc/'shared',inc/'um',SDK/'include'])))
    folder=BUILD/'sm-partitions'
    folder.mkdir(exist_ok=True,parents=True)
    src=ROOT/'tools/sm_partitions.cpp'
    exe=folder/'sm_partitions.exe'
    cmd=[compiler/'cl.exe','/nologo','/std:c++17','/W4','/EHsc','/MT','/utf-8','/O2',
         src,'/Fe:'+str(exe),'/link','/DYNAMICBASE','/NXCOMPAT','cuda.lib']
    rc,log=run(*cmd,env=env,cwd=folder)
    if rc:
        raise RuntimeError(log)
    if 'warning C' in log:
        print(log[:600])
    return exe, dict(msvc=vc.name,windows_sdk=lib.name,headers=hashes,trace_sha256=digest(src.with_name("trace_green.hpp")),
                     math_sha256=digest(src.with_name("green_math.hpp")),
                     source_sha256=digest(src),exe_sha256=digest(exe))

if __name__=='__main__':
    print(json.dumps(build()[1],indent=2))
