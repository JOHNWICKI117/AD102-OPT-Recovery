"""Compile the user-mode CUDA diagnostic against the pinned Windows SDKs."""
import json
import os
from pathlib import Path
from check_toolchain import ROOT, BUILD, PF86, digest, run, latest
from green_sdk import stage, SDK

def build(bound=False):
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
    folder=BUILD/('sm-bound' if bound else 'sm-partitions')
    folder.mkdir(exist_ok=True,parents=True)
    src=ROOT/'tools/sm_partitions.cpp'
    exe=folder/'sm_partitions.exe'
    cmd=[compiler/'cl.exe','/nologo','/std:c++17','/W4','/EHsc','/MT','/utf-8','/O2',
         src,'/Fe:'+str(exe),'/link','/DYNAMICBASE','/NXCOMPAT','cuda.lib']
    extra={}
    if bound:
        from affinity_kernel import compile_pair, sha
        from collect_affinity import PINS
        control,image,metadata=compile_pair()
        if (sha(control),sha(image))!=PINS:
            raise ValueError('unreviewed kernel')
        inc=folder/'affinity_image.inc'
        code='alignas(16) static const unsigned char affinity_image[]={\n'
        code+=''.join(','.join(map(str,image[j:j+32]))+',\n' for j in range(0,len(image),32))
        inc.write_bytes((code+'};\n').encode('ascii'))
        cmd[1:1]=['/DAD102_BOUND','/I'+str(folder)]
        extra=dict(image_sha256=metadata['affinity_sha256'],include_sha256=digest(inc))
    rc,log=run(*cmd,env=env,cwd=folder)
    if rc:
        raise RuntimeError(log)
    if 'warning C' in log:
        print(log[:600])
    return exe, dict(msvc=vc.name,windows_sdk=lib.name,headers=hashes,trace_sha256=digest(src.with_name("trace_green.hpp")),
                     math_sha256=digest(src.with_name("green_math.hpp")),
                     bound_sha256=digest(src.with_name("bound_probe.hpp")),
                     source_sha256=digest(src),exe_sha256=digest(exe),**extra)

if __name__=='__main__':
    print(json.dumps(build()[1],indent=2))
