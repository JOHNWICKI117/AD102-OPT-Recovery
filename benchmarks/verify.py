"""Run a bounded CUDA Driver API test on one explicit PCI address."""
import ctypes as c
from datetime import datetime
import os, sys, json, statistics, hashlib, re
from pathlib import Path
import numpy as np
from kernels import program
I,U,Q,P,S,B=c.c_int,c.c_uint,c.c_uint64,c.c_void_p,c.c_size_t,c.byref
here=Path(__file__).resolve().parent
sys32=Path(os.environ.get('SystemRoot', r'C:\Windows'))/'System32'
now=lambda: datetime.now().astimezone().isoformat(timespec='milliseconds')
def ck(code):
    if code: raise RuntimeError(f'CUDA/NVML result {code}')
def run(pci,r):
    cu=c.WinDLL(str(sys32/'nvcuda.dll'))
    nv=c.WinDLL(str(sys32/'nvml.dll'))
    d=I(); g=P(); ctx=P(); buf=Q()
    ck(cu.cuInit(0))
    ck(cu.cuDeviceGetByPCIBusId(B(d),pci.encode()))
    def attr(n):
        a=I();ck(cu.cuDeviceGetAttribute(B(a),n,d));return a.value
    name=c.create_string_buffer(128); ck(cu.cuDeviceGetName(name,128,d))
    cc=attr(75)*10+attr(76)
    r.update(gpu=name.value.decode(),cc=cc,sm=attr(16),pci=pci)
    if cc not in (86,89): raise RuntimeError("Unsupported CC")
    ck(nv.nvmlInit_v2())
    def poll(start=False):
        t=U();load=(U*2)();clock=U();pwr=U()
        ck(nv.nvmlDeviceGetTemperature(g,0,B(t)))
        ck(nv.nvmlDeviceGetUtilizationRates(g,B(load)))
        ck(nv.nvmlDeviceGetClockInfo(g,1,B(clock)))
        power=None if nv.nvmlDeviceGetPowerUsage(g,B(pwr)) else pwr.value
        r['samples'].append(dict(time=now(),temp_C=t.value,gpu_pct=load[0],sm_MHz=clock.value,power_mW=power))
        if t.value>=78 or (start and (t.value>=68 or load[0]>=50)):
            raise RuntimeError("temperature/load stop")
    try:
        ck(nv.nvmlDeviceGetHandleByPciBusId_v2(pci.encode(),B(g)))
        poll(True)
        ck(cu.cuDevicePrimaryCtxRetain(B(ctx),d));ck(cu.cuCtxSetCurrent(ctx))
        free=S();total=S();ck(cu.cuMemGetInfo_v2(B(free),B(total)))
        if free.value<512*1024**2:raise RuntimeError('low memory')
        blocks,threads,reps=2048,128,12
        n=blocks*threads
        host=np.empty((n,9),dtype='<u4')
        ck(cu.cuMemAlloc_v2(B(buf),S(host.nbytes)))
        r.update(threads_per_launch=n,timed_reps=reps)
        for mode in ['fp32','fp16x2','mma']:
            steps=128 if mode=='mma' else 192
            ptx=program(mode,cc,steps,0)[0]
            module=P();fn=P();a=P();b=P()
            ck(cu.cuModuleLoadData(B(module),ptx))
            ck(cu.cuModuleGetFunction(B(fn),module,b'probe'))
            ck(cu.cuEventCreate(B(a),0));ck(cu.cuEventCreate(B(b),0))
            rows=[]
            entry=dict(mode=mode,steps=steps,runs=rows,ptx_sha256=hashlib.sha256(ptx).hexdigest())
            r['trials'].append(entry)
            seen=set()
            for case in range(5):
                poll()
                _,x,y,ref,ops=program(mode,cc,steps,case)
                args=[buf,U(steps),U(x),U(y)]
                ptr=(P*4)(*[c.addressof(z) for z in args])
                def launch():
                    ck(cu.cuLaunchKernel(fn,blocks,1,1,threads,1,1,0,None,ptr,None))
                launch();ck(cu.cuCtxSynchronize())
                ck(cu.cuMemsetD32_v2(buf,U(0xffffffff),S(host.size)))
                ck(cu.cuEventRecord(a,None))
                for _ in range(reps): launch()
                ck(cu.cuEventRecord(b,None));ck(cu.cuEventSynchronize(b))
                ms=c.c_float();ck(cu.cuEventElapsedTime(B(ms),a,b))
                ck(cu.cuMemcpyDtoH_v2(P(host.ctypes.data),buf,S(host.nbytes)))
                poll()
                bad=int(np.count_nonzero(host[:,1:]!=ref))
                sm=np.unique(host[:,0]).tolist()
                seen.update(sm)
                rows.append(dict(case=case,x=x,y=y,ms=ms.value,TFLOPs=n*ops*steps*reps/(ms.value*1e9),
                                 sm_ids=sm,words=n*8,mismatch=bad,ref=ref.tolist()))
                if bad or 0xffffffff in sm: raise RuntimeError('unexpected output')
            entry.update(median=statistics.median(v['TFLOPs'] for v in rows),sm_ids=sorted(seen))
            if len(seen)!=r['sm']:raise RuntimeError('SM coverage inconclusive')
            ck(cu.cuEventDestroy_v2(a));ck(cu.cuEventDestroy_v2(b));ck(cu.cuModuleUnload(module))
        r['ok']=True
    finally:
        if buf.value: cu.cuMemFree_v2(buf)
        if ctx.value:
            cu.cuCtxSetCurrent(None)
            cu.cuDevicePrimaryCtxRelease_v2(d)
        nv.nvmlShutdown()

if __name__=='__main__':
    if len(sys.argv)!=2 or not re.fullmatch(r'[0-9A-Fa-f]{4,8}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}\.[0-7]',sys.argv[1]):
        raise SystemExit('usage: python benchmarks/verify.py <PCI BDF>')
    dest=here/'runs'/datetime.now().strftime('verify-%Y%m%d-%H%M%S-%f')
    dest.mkdir(parents=True)
    r=dict(start=now(),trials=[],samples=[],ok=False,numpy=np.__version__)
    try:
        run(sys.argv[1],r)
    except Exception as ex:
        r['error']=repr(ex)
        raise
    finally:
        r.update(end=now())
        (dest/'verify.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
        print(dest,r.get('error'),r.get('sm'),[(t['mode'],t.get('median'),len(t.get('sm_ids',[]))) for t in r['trials']])
