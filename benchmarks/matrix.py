"""Per-launch validation of nonuniform warp MMA tiles against exact CPU int32 products."""
from verify import I,U,Q,P,S,B,ck,now,here,sys32,c,np,datetime,json,hashlib,sys,re
from pathlib import Path

PTX=r""".version 8.0
.target sm_89
.address_size 64
.visible .entry matrix(.param .u64 mem) {
.reg .b32 %a<4>,%b<2>;
.reg .u32 %thread,%block,%n,%idx,%sm;
.reg .u64 %p,%off;
.reg .f32 %d<4>,%zero;
mov.u32 %thread,%tid.x;
mov.u32 %block,%ctaid.x;
mov.u32 %n,%ntid.x;
mad.lo.u32 %idx,%block,%n,%thread;
mul.wide.u32 %off,%idx,24;
ld.param.u64 %p,[mem];
add.u64 %p,%p,%off;
ld.global.v2.u32 {%a0,%a1},[%p];
ld.global.v2.u32 {%a2,%a3},[%p+8];
ld.global.v2.u32 {%b0,%b1},[%p+16];
mov.f32 %zero,0f00000000;
mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32 {%d0,%d1,%d2,%d3}, {%a0,%a1,%a2,%a3}, {%b0,%b1}, {%zero,%zero,%zero,%zero};
mov.u32 %sm,%smid;
st.global.v2.f32 [%p],{%d0,%d1};
st.global.v2.f32 [%p+8],{%d2,%d3};
st.global.u32 [%p+16],%sm;
st.global.u32 [%p+20],%idx;
ret;
}"""
def tiles(seed,warps):
    rng=np.random.default_rng(seed)
    a=rng.integers(-7,8,(warps,16,16),dtype=np.int32)
    b=rng.integers(-7,8,(warps,16,8),dtype=np.int32)
    # |sum| <= 16*49. FP16 operands and FP32 sums are exact for all these integers.
    cpu=a@b
    lane=np.arange(32)
    g=lane//4
    t=(lane%4)*2
    h=np.empty((warps,32,12),dtype='<f2')
    for j in range(8):
        h[:,:,j]=a[:,g+8*((j//2)%2),t+j%2+8*(j//4)]
    for j in range(4):
        h[:,:,8+j]=b[:,t+j%2+8*(j//2),g]
    return h.view('<u4'),cpu
def unpack(out):
    # Separately reconstruct output rows and columns in CPU array order.
    return out[:,:,:4].copy().view('<f4').reshape(-1,8,4,2,2).transpose(0,3,1,2,4).reshape(-1,16,8)
def run(pci,r):
    nv=c.WinDLL(str(sys32/'nvml.dll'));cu=c.WinDLL(str(sys32/'nvcuda.dll'))
    d=I();g=P();ctx=P();buf=Q();module=P();fn=P()
    ck(cu.cuInit(0));ck(cu.cuDeviceGetByPCIBusId(B(d),pci.encode()))
    attrs=[]
    for id in (75,76,16):
        v=I();ck(cu.cuDeviceGetAttribute(B(v),id,d));attrs.append(v.value)
    if attrs!=[8,9,66]:raise RuntimeError('requires baseline CC 8.9 / 66 SM')
    ck(nv.nvmlInit_v2())
    def sample(initial=False):
        t=U();load=(U*2)()
        ck(nv.nvmlDeviceGetTemperature(g,0,B(t)));ck(nv.nvmlDeviceGetUtilizationRates(g,B(load)))
        r['samples'].append([now(),t.value,load[0]])
        if t.value>=78 or (initial and (t.value>=68 or load[0]>=50)):
            raise RuntimeError('load or temperature stop')
    try:
        ck(nv.nvmlDeviceGetHandleByPciBusId_v2(pci.encode(),B(g)));sample(True)
        ck(cu.cuDevicePrimaryCtxRetain(B(ctx),d));ck(cu.cuCtxSetCurrent(ctx))
        err=c.create_string_buffer(8192)
        rc=cu.cuModuleLoadDataEx(B(module),PTX.encode(),2,(I*2)(5,6),(P*2)(c.addressof(err),8192))
        if rc: raise RuntimeError((rc,err.value.decode(errors='replace')))
        ck(cu.cuModuleGetFunction(B(fn),module,b'matrix'))
        blocks=2048;warps=blocks*4;size=S(warps*32*24)
        ck(cu.cuMemAlloc_v2(B(buf),size))
        ptr=(P*1)(c.addressof(buf))
        for seed in [1229,1729,2718,5772,6601]:
            h,cpu=tiles(seed,warps)
            sample()
            ck(cu.cuMemcpyHtoD_v2(buf,P(h.ctypes.data),size))
            ck(cu.cuLaunchKernel(fn,blocks,1,1,128,1,1,0,None,ptr,None))
            ck(cu.cuCtxSynchronize())
            ck(cu.cuMemcpyDtoH_v2(P(h.ctypes.data),buf,size))
            sample()
            f=unpack(h)
            bad=int(np.count_nonzero(f!=cpu))
            idxbad=int(np.count_nonzero(h[:,:,5].ravel()!=np.arange(warps*32)))
            sm=np.unique(h[:,:,4]).tolist()
            r['cases'].append(dict(seed=seed,tiles=warps,scalars=int(f.size),sm=sm,
                cpu_sha256=hashlib.sha256(cpu.astype('<f4').tobytes()).hexdigest(),
                gpu_sha256=hashlib.sha256(f.tobytes()).hexdigest(),errors=bad,index_errors=idxbad))
            if bad or idxbad or len(sm)!=66:raise RuntimeError('incorrect output or incomplete coverage')
        r['ok']=True
    finally:
        if buf.value:cu.cuMemFree_v2(buf)
        if module.value:cu.cuModuleUnload(module)
        if ctx.value:cu.cuCtxSetCurrent(None);cu.cuDevicePrimaryCtxRelease_v2(d)
        nv.nvmlShutdown()

if __name__=='__main__':
    if len(sys.argv)!=2 or not re.fullmatch(r'[0-9A-Fa-f]{4,8}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}\.[0-7]',sys.argv[1]):
        raise SystemExit('usage: python benchmarks/matrix.py <PCI BDF>')
    path=here/'runs'/datetime.now().strftime('matrix-%Y%m%d-%H%M%S-%f')
    path.mkdir(parents=True)
    r=dict(start=now(),pci=sys.argv[1],samples=[],cases=[],ok=False,numpy=np.__version__,ptx=hashlib.sha256(PTX.encode()).hexdigest())
    try:
        run(sys.argv[1],r)
    except Exception as e:
        r['error']=str(e)
        raise
    finally:
        r['end']=now()
        (path/'matrix.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf8')
        print(path,r['ok'],[(x['scalars'],x['errors'],x['index_errors'],len(x['sm']),x['gpu_sha256']==x['cpu_sha256']) for x in r['cases']],r['samples'])
