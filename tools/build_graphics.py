"""Build only our own query; require reviewed header hashes. No driver installation."""
from check_toolchain import ROOT, BUILD, PF86, latest, run, digest
import os, json
from pathlib import Path

def build(agility=False):
    include=ROOT/'references/downloads/vk-headers'
    trusted={'vk_platform.h':'6103e0dd164567caaf887a18ea0f8c267e227ad4afaf94437bd9919b8d50d050',
             'vulkan_core.h':'d5d48fa8fedf9804e1dcf17af4c1e177ba20bbd3c38f7f619b8cf378feb7c332'}
    for name,sha in trusted.items():
        if digest(include/name)!=sha:
            raise ValueError("Khronos header mismatch: "+name)
    vswhere=PF86/'Microsoft Visual Studio/Installer/vswhere.exe'
    rc,s=run(vswhere,'-latest','-products','*','-requires','Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-property','installationPath','-utf8')
    if rc or not s: raise RuntimeError('Visual C++ required')
    vc=latest(Path(s)/'VC/Tools/MSVC','bin/Hostx64/x64/cl.exe')
    sdk=PF86/'Windows Kits/10'
    lib=latest(sdk/'Lib','um/x64/d3d12.lib')
    inc=sdk/'Include'/lib.name
    compiler=vc/'bin/Hostx64/x64'
    env=dict(os.environ)
    for v in ('CL','_CL_','LINK','_LINK_'): env.pop(v,None)
    env.update(PATH=str(compiler)+os.pathsep+str(Path(os.environ['SystemRoot'])/'System32'),
               VSLANG='1033',LIB=os.pathsep.join(map(str,[vc/'lib/x64',lib/'um/x64',lib/'ucrt/x64'])),
               INCLUDE=os.pathsep.join(map(str,[vc/'include',inc/'ucrt',inc/'shared',inc/'um',inc/'winrt',include])))
    BUILD.mkdir(exist_ok=True)
    src=ROOT/'tools/graphics_probe.cpp'
    exe=BUILD/('graphics_agility.exe' if agility else 'graphics_probe.exe')
    if agility and digest(BUILD/'D3D12/D3D12Core.dll')!='8a23d826b25b4329522ff451cb52b7f2b34d7f2913cfeb878371ce8bd765fe2d':
        raise ValueError('Application-local runtime digest mismatch')
    cmd=[compiler/'cl.exe','/nologo','/std:c++17','/W4','/WX','/EHsc','/MT','/utf-8','/O2',
         src,'/Fe:'+str(exe),'/link','/DYNAMICBASE','/NXCOMPAT','dxgi.lib','d3d12.lib']
    if agility: cmd.insert(1,'/DLOCAL_AGILITY')
    rc,log=run(*cmd,env=env,cwd=BUILD)
    if rc: raise RuntimeError(log)
    record=dict(msvc=vc.name,sdk=lib.name,source_sha256=digest(src),exe_sha256=digest(exe),headers=trusted)
    if agility: record['app_local_d3d12core']=digest(BUILD/'D3D12/D3D12Core.dll')
    return exe,record

if __name__=='__main__':
    exe,info=build()
    print(json.dumps(info,indent=2))
