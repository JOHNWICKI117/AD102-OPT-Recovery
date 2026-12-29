"""Collect public Windows/NVIDIA readbacks. No driver installation or MMIO."""
import ctypes as c
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SYS = Path(os.environ.get('SystemRoot',r'C:\Windows')) / 'System32'
U, P = c.c_uint32, c.c_void_p
# NVIDIA/nvapi @ 51e5aae4bc40c3ccd3fb7d4dfd94256e7bfc496e nvapi_interface.h L32-89
IDS = dict(Initialize=0x0150e828, Unload=0xd22bdd7e, EnumPhysicalGPUs=0xe5ac921f,
           GetBusId=0x1be0b8e5, GetBusSlotId=0x2a0a350f, GetArchInfo=0xd8265d24,
           GetGpuCoreCount=0xc7026a87, GetShaderSubPipeCount=0x0be17923,
           GetPCIIdentifiers=0x2ddfb66e, GetGPUInfo=0xafd1b02c)
def now():
    return dt.datetime.now().astimezone().isoformat(timespec='milliseconds')

def nvapi():
    lib = c.WinDLL(str(SYS/'nvapi64.dll'))
    query = lib.nvapi_QueryInterface
    query.restype, query.argtypes = P,[U]
    def call(name,*args):
        addr = query(IDS[name])
        if not addr:
            return None
        return c.CFUNCTYPE(c.c_int,*([P]*len(args)))(addr)(*args)
    rows = []
    if call('Initialize') != 0:
        raise RuntimeError("NvAPI_Initialize failed")
    try:
        gpus, count = (P*64)(), U()
        if call('EnumPhysicalGPUs',gpus,c.byref(count)) != 0 or count.value>64:
            raise RuntimeError("NvAPI_EnumPhysicalGPUs failed")
        for gpu in list(gpus)[:count.value]:
            d = {'status':{}}
            for name in ('GetBusId','GetBusSlotId','GetGpuCoreCount','GetShaderSubPipeCount'):
                v = U()
                rc = call(name,gpu,c.byref(v))
                d['status'][name] = rc
                d[name] = v.value if rc==0 else None
            pci = [U() for _ in range(4)]
            rc = call('GetPCIIdentifiers',gpu,*map(c.byref,pci))
            d['status']['GetPCIIdentifiers'] = rc
            if rc==0:
                d['pci_device'],d['subsystem'],d['rev'],d['ext_device'] = [f'{x.value:08X}' for x in pci]
            info = (U*4)((2<<16) | 16,0,0,0)
            rc = call('GetArchInfo',gpu,info)
            d['status']['GetArchInfo'] = rc
            if rc==0:
                arch,impl,rev = info[1:]
                d.update(architecture=hex(arch),implementation=hex(impl),revision=hex(rev),
                         die={(0x190,2):'AD102',(0x190,3):'AD103',(0x190,4):'AD104',
                              (0x170,2):'GA102'}.get((arch,impl)))
            # nvapi.h NV_GPU_INFO_V2 (80 bytes). Four leading words include reserved fields.
            extra=(U*20)((2<<16) | 80)
            rc=call('GetGPUInfo',gpu,extra)
            d['info_v2_rc']=rc
            d['rt_cores']=extra[4] if rc==0 else None
            d['tensor_cores']=extra[5] if rc==0 else None
            rows.append(d)
    finally:
        call('Unload')
    return rows

def windows():
    f=U()
    ok=c.WinDLL(str(SYS/'kernel32.dll')).GetFirmwareType(c.byref(f))
    ps = r"""
    $ErrorActionPreference='Stop'
    [Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
    $os=Get-CimInstance Win32_OperatingSystem
    $displays=@(Get-PnpDevice -Class Display -PresentOnly | ForEach-Object {
        [ordered]@{name=$_.FriendlyName;id=($_.InstanceId -split '\\')[1];status=$_.Status;problem=[string]$_.Problem}
    })
    $sb=Get-ItemPropertyValue -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\State' -Name UEFISecureBootEnabled -ErrorAction SilentlyContinue
    $drv=Get-CimInstance Win32_SystemDriver -Filter "Name='nvlddmkm'"
    [ordered]@{build=$os.Version;last_boot=$os.LastBootUpTime.ToString('o');secure_boot=$sb;nvlddmkm=$drv.State;displays=$displays} | ConvertTo-Json -Depth 5 -Compress
    """
    raw = subprocess.check_output([str(SYS/'WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-NonInteractive','-Command',ps],timeout=60)
    return dict(json.loads(raw.decode('utf-8-sig')),boot_mode=({1:'BIOS',2:'UEFI'}.get(f.value) if ok else None))

def capture(out):
    out.mkdir(parents=True,exist_ok=False)
    report={'start':now(),'source':'LIVE_USER_MODE','mmio':None,'errors':{}}
    for key,fn in [('windows',windows),('nvapi',nvapi)]:
        try:
            report[key]=fn()
        except Exception as e:
            report['errors'][key]=str(e)
    smi=str(SYS/'nvidia-smi.exe')
    xml=subprocess.check_output([smi,'-q','-x'],timeout=40)
    (out/'smi.xml').write_bytes(xml)
    # Process names in Win32 nvidia-smi may contain unescaped or non-UTF8 bytes.
    # Preserve raw XML locally. Exclude only the process lists from the parser.
    clean=re.sub(rb'<processes>.*?</processes>',b'<processes/>',xml,flags=re.S)
    doc=ET.fromstring(clean.decode('utf-8',errors='replace'))
    report['driver']=doc.findtext('driver_version')
    report['cuda_umd']=doc.findtext('cuda_version')
    paths='product_name product_architecture vbios_version pci/pci_bus_id pci/pci_device_id pci/pci_sub_system_id driver_model/current_dm display_active gsp_firmware_version bar1_memory_usage/total fb_memory_usage/total temperature/gpu_temp utilization/gpu_util gpu_power_readings/current_power_limit gpu_power_readings/default_power_limit'.split()
    report['smi']=[{p:g.findtext(p) for p in paths} for g in doc.findall('gpu')]
    fields='index,name,pci.bus_id,pci.device_id,pci.sub_device_id,vbios_version,driver_version,compute_cap,temperature.gpu,power.limit,power.default_limit'
    csv=subprocess.check_output([smi,'--query-gpu='+fields,'--format=csv'],timeout=30)
    (out/'gpu.csv').write_bytes(csv)
    report['end']=now()
    report['sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}
    data=json.dumps(report,ensure_ascii=False,indent=2)
    (out/'inventory.json').write_text(data+'\n',encoding='utf-8')
    print(data)
    if report['errors']:
        raise RuntimeError('incomplete inventory')
    return report

if __name__=='__main__':
    capture(ROOT/'dumps'/dt.datetime.now().strftime('live-%Y%m%d-%H%M%S-%f'))
