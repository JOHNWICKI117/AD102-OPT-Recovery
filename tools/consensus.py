"""Read documented user-mode properties, bind adapters locally, never output UUID/LUID."""
import argparse, contextlib, ctypes as c, datetime as dt, json, os, re, subprocess, uuid
from pathlib import Path
from capture import capture, ROOT, SYS, P, U
from build_graphics import build,digest
from prepare_graphics import check_signatures

def req(condition,msg):
    if not condition: raise ValueError(msg)
def normalize(bdf):
    m=re.fullmatch(r'([0-9A-Fa-f]{4,8}):([0-9A-Fa-f]{2}):([0-9A-Fa-f]{2})\.([0-7])',bdf)
    req(m is not None,'invalid PCI address')
    d,b,s,f=[int(x,16) for x in m.groups()]
    req(d<65536 and s<32,'PCI address out of range')
    return f'{d:04X}:{b:02X}:{s:02X}.{f}'
def unique(rows):
    req(len(rows)==1,'expected one matched adapter')
    return rows[0]
def xml_uuid(p,bdf):
    # Match exactly one GPU block, do not parse or persist process names.
    raw=p.read_bytes()
    groups=re.findall(rb'<gpu id="([^"]+)">(.*?)</gpu>',raw,re.S)
    payload=unique([b for name,b in groups if normalize(name.decode())==bdf])
    key=unique(re.findall(rb'<uuid>GPU-([0-9a-fA-F-]{36})</uuid>',payload)).decode()
    return uuid.UUID(key).bytes
def api_calls(bdf):
    nv=c.WinDLL(str(SYS/'nvml.dll')); cu=c.WinDLL(str(SYS/'nvcuda.dll'))
    def ok(code):
        if code: raise RuntimeError('public device API result '+str(code))
    d=c.c_int();g=P();bc=bdf.encode();bp=c.byref
    ok(cu.cuInit(0)); ok(cu.cuDeviceGetByPCIBusId(bp(d),bc))
    def attr(key):
        v=c.c_int();ok(cu.cuDeviceGetAttribute(bp(v),key,d));return v.value
    luid=(c.c_ubyte*8)();mask=U();dev_uuid=(c.c_ubyte*16)()
    ok(cu.cuDeviceGetLuid(luid,bp(mask),d))
    ok(cu.cuDeviceGetUuid_v2(dev_uuid,d))
    out=dict(cuda_sm=attr(16),cuda_cc=[attr(75),attr(76)],cuda_threads_per_sm=attr(39),
             cuda_warp=attr(10),node_mask=mask.value)
    ok(nv.nvmlInit_v2())
    try:
        ok(nv.nvmlDeviceGetHandleByPciBusId_v2(bc,bp(g)))
        u=c.create_string_buffer(128)
        ok(nv.nvmlDeviceGetUUID(g,u,len(u)))
        req(u.value.startswith(b'GPU-') and uuid.UUID(u.value[4:].decode()).bytes==bytes(dev_uuid),'CUDA/NVML UUID differ')
        bar=(c.c_uint64*3)()
        ok(nv.nvmlDeviceGetBAR1MemoryInfo(g,bp(bar)))
        cores=U(); rc=nv.nvmlDeviceGetNumGpuCores(g,bp(cores))
        out.update(nvml_core_count=cores.value if rc==0 else None,nvml_core_rc=rc,bar1_bytes=bar[0])
        return out,bytes(dev_uuid),bytes(luid).hex().upper()
    finally:
        nv.nvmlShutdown()

def match(vks,bdf,luid):
    vk=unique([v for v in vks if v.get('bdf') and normalize(v['bdf'])==bdf])
    req(re.fullmatch('[A-F0-9]{16}',luid) and int(luid,16)!=0 and vk.get('local_luid')==luid and vk['dxgi_matched'] is True,'DXGI/Vulkan/CUDA LUID mismatch')
    return {k:v for k,v in vk.items() if k!='local_luid'}

NV_STATUS={'GetBusId','GetBusSlotId','GetGpuCoreCount','GetShaderSubPipeCount','GetPCIIdentifiers','GetArchInfo'}
def zero(rc):
    return type(rc) is int and rc==0

def check(v,osvk,api,inv,after,bdf):
    req(normalize(bdf)==bdf and bdf.startswith('0000:') and bdf.endswith('.0'),'domain/function not supported by NVAPI binding')
    req(not inv['errors'] and not after['errors'],'incomplete inventory')
    req(inv['driver']==after['driver'] and inv['nvapi']==after['nvapi'],'device or driver changed')
    req(inv['windows']['last_boot']==after['windows']['last_boot'],'boot changed')
    req(all(w['windows']['nvlddmkm']=='Running' for w in (inv,after)),'driver not running')
    g=unique([g for g in inv['smi'] if normalize(g['pci/pci_bus_id'])==bdf])
    g2=unique([g for g in after['smi'] if normalize(g['pci/pci_bus_id'])==bdf])
    req(all(g[k]==g2[k] for k in ('pci/pci_device_id','pci/pci_sub_system_id','vbios_version','bar1_memory_usage/total')),'identity or BAR changed')
    _,bus,slot=bdf.split(':')
    card=unique([d for d in inv['nvapi'] if d['GetBusId']==int(bus,16) and d['GetBusSlotId']==int(slot[:2],16) and d['pci_device']==g['pci/pci_device_id']])
    req(card['die']=='AD102' and g['pci/pci_device_id']=='268910DE','not a validated AD102 SKU')
    req(card['subsystem']==g['pci/pci_sub_system_id']==v['dxgi_subsys'],'SUBSYS conflict')
    req(v['device']+v['vendor']==card['pci_device'] and v['dxgi_rev']==int(card['rev'],16),'device mismatch')
    req(set(card['status'])==NV_STATUS and all(map(zero,card['status'].values())) and zero(card['info_v2_rc']),'unsupported NVAPI')
    req(zero(api['nvml_core_rc']) and type(card['GetShaderSubPipeCount']) is int and card['GetShaderSubPipeCount']>0,'missing driver counter')
    for item in (v,osvk):
        req(normalize(item['bdf'])==bdf and item['dxgi_matched'] is True and item['d3d_create']=='00000000','graphics binding')
        nodes=(item['vk_node_mask'],api['node_mask'],item['d3d_node_count'])
        req(all(type(n) is int and n==1 for n in nodes),'ambiguous linked adapter')
        req(item['d3d_core'] in ('app','system'),'D3D12Core origin unknown')
        req((item['options16']=='00000000' and type(item['gpu_upload_heaps']) is bool) or
            (item['options16']!='00000000' and item['gpu_upload_heaps'] is None),'OPTIONS16 interpretation')
    for k in ['bdf','vk_sm_count','vk_warps_per_sm','device','vendor','dxgi_subsys','dxgi_rev','d3d_total_lanes','local_heaps']:
        req(v[k]==osvk[k], 'runtime disagreement '+k)
    req(api['cuda_cc']==[8,9] and api['cuda_sm']==v['vk_sm_count']>0,'CUDA/Vulkan SM disagreement')
    req(api['cuda_threads_per_sm']==v['vk_warps_per_sm']*api['cuda_warp'],'warp capacity mismatch')
    req(v['d3d_total_lanes']==card['GetGpuCoreCount']==api['nvml_core_count']>0,'core/lanes disagreement')
    sm=api['cuda_sm']
    req(type(sm) is int and 0<sm<=144 and sm%2==0 and 128*sm==card['GetGpuCoreCount'],'AD102 SM/core mismatch')
    req(card['rt_cores']==sm and card['tensor_cores']==4*sm,'AD102 RT/Tensor counts differ')
    req(api['bar1_bytes']==int(g['bar1_memory_usage/total'].split()[0])*2**20,'BAR1 mismatch')
    return dict(die=card['die'],revision=card['revision'],driver=inv['driver'],subsystem=card['subsystem'],
                vbios=g['vbios_version'],rt=card['rt_cores'],tensor=card['tensor_cores'],
                nvapi_cores=card['GetGpuCoreCount'],nvapi_subpipes=card['GetShaderSubPipeCount'],
                **api,graphics=v,os_d3d_core=osvk['d3d_core'],os_options16=osvk['options16'],os_gpu_upload_heaps=osvk['gpu_upload_heaps'],
                attributed_physical_gpcs=None,current_masks=None,confirmed_recovery=False)

def collect(bdf):
    bdf=normalize(bdf)
    trust=check_signatures()
    builds=[build(False),build(True)]
    out=ROOT/'dumps'/dt.datetime.now().strftime('consensus-%Y%m%d-%H%M%S-%f')
    out.mkdir()
    with open(os.devnull,'w') as sink, contextlib.redirect_stdout(sink):
        inv=capture(out/'before')
    api,token,luid=api_calls(bdf)
    vk=[]
    for exe,metadata in builds:
        req(digest(exe)==metadata['exe_sha256'],'probe changed')
        raw=subprocess.check_output([str(exe)],cwd=exe.parent,timeout=35)
        vk.append(match([json.loads(s) for s in raw.splitlines()],bdf,luid))
    again,t2,l2=api_calls(bdf)
    req(again==api and t2==token and l2==luid,'device changed during interval')
    with open(os.devnull,'w') as sink, contextlib.redirect_stdout(sink):
        after=capture(out/'after')
    req(xml_uuid(out/'before/smi.xml',bdf)==token==xml_uuid(out/'after/smi.xml',bdf),'UUID conflict')
    summary=check(vk[1],vk[0],api,inv,after,bdf)
    same=None
    req(check_signatures()==trust,'graphics files changed')
    report=dict(schema=2,runtime_files=trust,start=inv['start'],end=after['end'],bdf=bdf,uuid_matches_early_smi=same,
                equal_live_uuid=True,equal_live_luid=True,boot=inv['windows']['last_boot'],
                builds=[m for exe,m in builds],summary=summary)
    (out/'inputs.json').write_text(json.dumps(dict(graphics=vk,api=api),indent=2),encoding='utf8')
    report['files']={p.relative_to(ROOT).as_posix():digest(p) for p in sorted(out.rglob('*')) if p.is_file()}
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(out/'result.json')
    print(json.dumps({k:v for k,v in report.items() if k not in ('builds','files')},indent=2))

def replay(path):
    doc=json.loads(path.read_bytes())
    req(doc['schema']==2 and len(doc['runtime_files'])==9 and all(r['status']=='Valid' for r in doc['runtime_files']),'module evidence')
    req(doc['equal_live_uuid'] is True and doc['equal_live_luid'] is True,'incomplete adapter binding')
    files=doc['files']
    for rel,h in files.items():
        p=(ROOT/rel).resolve()
        req(p.is_relative_to((ROOT/'dumps').resolve()) and digest(p)==h,'evidence changed')
    p=unique([ROOT/rel for rel in files if rel.endswith('/inputs.json')]).parent
    required={'inputs.json'}|{s+'/'+f for s in ('before','after') for f in ('smi.xml','gpu.csv','inventory.json')}
    req(set(files)=={(p/r).relative_to(ROOT).as_posix() for r in required},'missing input')
    obs=json.loads((p/'inputs.json').read_bytes())
    inv,after=[json.loads((p/k/'inventory.json').read_bytes()) for k in ('before','after')]
    for phase,raw in [('before',inv),('after',after)]:
        for name in ('smi.xml','gpu.csv'):
            req(raw['sha256'][name]==digest(p/phase/name),'captured file changed')
    bdf=doc['bdf']
    req(inv['start']==doc['start'] and after['end']==doc['end'] and inv['windows']['last_boot']==doc['boot'],'time mismatch')
    req(check(obs['graphics'][1],obs['graphics'][0],obs['api'],inv,after,bdf)==doc['summary'],'summary mismatch')
    req(dt.datetime.fromisoformat(inv['end'])<=dt.datetime.fromisoformat(after['start']),'capture order')
    key=xml_uuid(p/'before/smi.xml',bdf)
    req(key==xml_uuid(p/'after/smi.xml',bdf),'different devices')
    print('PASS: saved public values and XML identity. Live LUID tested in memory only.')

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    g=ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--collect',metavar='BDF')
    g.add_argument('--check',type=Path)
    opt=ap.parse_args()
    if opt.collect: collect(opt.collect)
    else: replay(opt.check)
