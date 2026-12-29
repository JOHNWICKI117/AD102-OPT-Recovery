"""Run a fixed SM89 affinity observation between two CUDA lane-ID controls."""
import argparse
import ctypes as c
import json
from datetime import datetime
import numpy as np

from affinity_kernel import compile_pair, ROOT, sha
from collect_green import SYS, api_calls, check_device, monitor, normalize, require

PINS = ('59d87e61e203383cacd9b6461c6a55759cf207eebeb98340e29f42fe2c609882',
        'e034c74af6f86a40b244753d3515aeab14318ca57c11377628de83342ea73d9b')
TRIALS = [('lane', 2048), ('affinity', 2048), ('affinity', 4096),
          ('affinity', 3072), ('lane', 4096)]


def validate(array, mode, n):
    idx, sm0, value, sm1 = array.T
    require(np.array_equal(idx, np.arange(len(array))) and np.array_equal(sm0, sm1)
            and 0xffffffff not in array and len(set(sm0)) == n, 'invalid coverage or incomplete result')
    require(np.all(sm0.reshape(-1, 32) == sm0[::32, None]), 'warp ID mismatch')
    if mode == 'lane':
        require(np.array_equal(value, idx % 32), 'lane control')
    else:
        require(mode == 'affinity' and np.all(value.reshape(-1, 32) == value[::32, None]), 'intra-warp difference')
    return [[int(s), int((sm0 == s).sum()) // 32,
             sorted(map(int, set(value[sm0 == s]))) if mode == 'affinity' else []] for s in np.unique(sm0)]


def measure(bdf, n):
    bdf = normalize(bdf)
    lane, affinity, build = compile_pair()
    require((sha(lane), sha(affinity)) == PINS, 'unreviewed build')
    binding = api_calls(bdf)
    check_device(binding[0], n)
    pre = monitor(bdf)
    print('before', pre, flush=True)
    require(0 < pre['temp_c'] < 65 and 0 <= pre['busy_pct'] < 50 and pre['free_mib'] >= 1024, 'load stop')
    cu = c.WinDLL(str(SYS/'nvcuda.dll'))
    ptr, ref, size = c.c_void_p, c.byref, c.c_size_t
    dev, ctx, mem = c.c_int(), ptr(), c.c_uint64()
    def call(name, *args):
        rc = getattr(cu, name)(*args)
        if rc:
            raise RuntimeError((name, rc))
    folder = ROOT/'dumps'/datetime.now().strftime('affinity-%Y%m%d-%H%M%S-%f')
    folder.mkdir(parents=True, exist_ok=False)
    print(folder, flush=True)
    call('cuInit', 0)
    call('cuDeviceGetByPCIBusId', ref(dev), bdf.encode('ascii'))
    call('cuDevicePrimaryCtxRetain', ref(ctx), dev)
    runs = []
    try:
        call('cuCtxSetCurrent', ctx)
        call('cuMemAlloc_v2', ref(mem), size(4096 * 32 * 16))
        args = (ptr * 1)(c.addressof(mem))
        for i, (mode, blocks) in enumerate(TRIALS):
            module, fn = ptr(), ptr()
            image = c.create_string_buffer(lane if mode == 'lane' else affinity)
            call('cuModuleLoadData', ref(module), image)
            try:
                call('cuModuleGetFunction', ref(fn), module, b'observe')
                array = np.empty((blocks*32, 4), dtype='<u4')
                call('cuMemsetD32_v2', mem, c.c_uint(0xffffffff), size(array.size))
                call('cuLaunchKernel', fn, blocks, 1, 1, 32, 1, 1, 0, None, args, None)
                call('cuCtxSynchronize')
                call('cuMemcpyDtoH_v2', ptr(array.ctypes.data), mem, size(array.nbytes))
            finally:
                call('cuModuleUnload', module)
            raw = array.tobytes()
            (folder/f'{i}.bin').write_bytes(raw)
            rows = validate(array, mode, n)
            runs.append(dict(mode=mode, blocks=blocks, rows=rows, sha256=sha(raw)))
            print(mode, blocks, len(rows), 'SMs', 'distinct values', len(set(array[:, 2])),
                  sorted(map(int,set(array[:, 2])))[:12], flush=True)
    finally:
        if mem.value:
            cu.cuMemFree_v2(mem)
        cu.cuCtxSetCurrent(None)
        cu.cuDevicePrimaryCtxRelease_v2(dev)
    post = monitor(bdf)
    print('after', post)
    require(binding == api_calls(bdf) and pre['driver'] == post['driver'] and 0 < post['temp_c'] < 65,
            'identity or temperature stop')
    meta = dict(sm_count=n, before=pre, after=post, build=build, runs=runs)
    (folder/'meta.json').write_text(json.dumps(meta, indent=2)+'\n', encoding='utf8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('bdf')
    p.add_argument('--expect-sm', type=int, choices=(66, 68), default=66)
    a = p.parse_args()
    measure(a.bdf, a.expect_sm)
