"""Short user-mode PTX timing experiment for a 2689. No counters or profiling API."""
import argparse
import ctypes as c
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from collect_green import monitor, normalize, check_device, require, SYS, api_calls

PTX = b""".version 8.0
.target sm_89
.address_size 64
.visible .entry clock_sample(.param .u64 out) {
.reg .u64 %p,%off,%g0,%g1,%c0,%c1;
.reg .u32 %sm0,%sm1,%i,%x,%lane,%k;
.reg .pred %pred;
mov.u32 %i,%ctaid.x;
mov.u32 %lane,%tid.x;
mov.u32 %sm0,%smid;
mov.u64 %g0,%globaltimer;
mov.u64 %c0,%clock64;
mov.u32 %x,%i;
mov.u32 %k,2048;
LOOP:
mad.lo.u32 %x,%x,1664525,1013904223;
sub.u32 %k,%k,1;
setp.ne.u32 %pred,%k,0;
@%pred bra LOOP;
mov.u64 %c1,%clock64;
mov.u64 %g1,%globaltimer;
mov.u32 %sm1,%smid;
setp.ne.u32 %pred,%lane,0;
@%pred bra DONE;
ld.param.u64 %p,[out];
mul.wide.u32 %off,%i,48;
add.u64 %p,%p,%off;
st.global.v2.u64 [%p],{%g0,%g1};
st.global.v2.u64 [%p+16],{%c0,%c1};
st.global.v4.u32 [%p+32],{%i,%x,%sm0,%sm1};
DONE:
ret;
}
"""
PROFILES = {'first': (4096, 2048, 12), 'replica': (1536, 4096, 12)}


def check(raw, count, steps):
    fields = raw.view('<u4').reshape(len(raw), 12)
    idx = np.arange(len(raw), dtype='<u4')
    x = idx.copy()
    for _ in range(steps):
        x = x * 1664525 + 1013904223
    require(np.array_equal(fields[:, 8], idx) and np.array_equal(fields[:, 9], x), 'wrong block data')
    sm = fields[:, 10]
    require(np.array_equal(sm, fields[:, 11]) and len(set(sm)) == count and 0xffffffff not in sm, 'SM coverage')
    for i in (0, 2):
        delta = raw[:, i+1].astype(np.int64) - raw[:, i].astype(np.int64)
        require(np.all(delta > 0), f'timer {i} min/median/max {delta.min()} {np.median(delta)} {delta.max()}')
    return sm


def sample(bdf, count, profile):
    blocks, steps, reps = PROFILES[profile]
    ptx = PTX.replace(b'%k,2048', b'%k,' + str(steps).encode('ascii'))
    bdf = normalize(bdf)
    binding = api_calls(bdf)
    check_device(binding[0], count)
    before = monitor(bdf)
    require(0 < before['temp_c'] < 65 and 0 <= before['busy_pct'] < 50 and
            before['free_mib'] >= 1024, 'temperature/load/memory stop')
    print(before, flush=True)
    cu = c.WinDLL(str(SYS/'nvcuda.dll'))
    ptr, ref, size = c.c_void_p, c.byref, c.c_size_t
    dev, ctx, mod, fn, mem = c.c_int(), ptr(), ptr(), ptr(), c.c_uint64()
    def call(fname, *args):
        rc = getattr(cu, fname)(*args)
        if rc:
            raise RuntimeError((fname, rc))
    call('cuInit', 0)
    call('cuDeviceGetByPCIBusId', ref(dev), bdf.encode('ascii'))
    call('cuDevicePrimaryCtxRetain', ref(ctx), dev)
    samples = np.empty((reps, blocks, 6), dtype='<u8')
    try:
        call('cuCtxSetCurrent', ctx)
        call('cuModuleLoadData', ref(mod), ptx)
        call('cuModuleGetFunction', ref(fn), mod, b'clock_sample')
        call('cuMemAlloc_v2', ref(mem), size(samples[0].nbytes))
        args = (ptr * 1)(c.addressof(mem))
        for raw in samples:
            call('cuMemsetD32_v2', mem, c.c_uint(0xffffffff), size(raw.nbytes // 4))
            call('cuLaunchKernel', fn, blocks, 1, 1, 32, 1, 1, 0, None, args, None)
            call('cuCtxSynchronize')
            call('cuMemcpyDtoH_v2', ptr(raw.ctypes.data), mem, size(raw.nbytes))
            check(raw, count, steps)
    finally:
        if mem.value:
            cu.cuMemFree_v2(mem)
        if mod.value:
            cu.cuModuleUnload(mod)
        cu.cuCtxSetCurrent(None)
        cu.cuDevicePrimaryCtxRelease_v2(dev)
    after = monitor(bdf)
    require(0 < after['temp_c'] < 65 and before['driver'] == after['driver']
            and binding == api_calls(bdf), 'identity, driver or temperature changed')
    folder = ROOT / 'dumps' / datetime.now().strftime('clocks-%Y%m%d-%H%M%S-%f')
    folder.mkdir(exist_ok=False, parents=True)
    record = samples.tobytes()
    (folder/'timing.bin').write_bytes(record)
    meta = dict(before=before, after=after, sm_count=count, reps=reps, blocks=blocks,
                ptx_sha256=hashlib.sha256(ptx).hexdigest(),
                timing_sha256=hashlib.sha256(record).hexdigest())
    (folder/'meta.json').write_text(json.dumps(meta, indent=2)+'\n', encoding='utf8')
    print(after, folder)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('bdf')
    p.add_argument('--expect-sm', type=int, default=66, choices=(66, 68))
    p.add_argument('--profile', choices=PROFILES, default='first')
    args = p.parse_args()
    sample(args.bdf, args.expect_sm, args.profile)
