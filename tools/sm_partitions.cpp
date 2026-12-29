// Query public CUDA resource attributes. Only the calling process owns the resources.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <cuda.h>
#pragma warning(push)
#pragma warning(disable:4324)
#include <cupti_activity.h>
#pragma warning(pop)
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <array>
#include <map>
#include <vector>
#include <string>
#include <mutex>
#include <stdexcept>
#include <utility>
#include <algorithm>

static void check(CUresult rc, const char* op) {
    if (rc!=CUDA_SUCCESS) {
        const char* name=nullptr;
        cuGetErrorName(rc,&name);
        std::fprintf(stderr,"%s code=%d %s\n",op,int(rc),name?name:"unknown");
        throw std::runtime_error("driver call failed");
    }
}
#define CUDA_OK(fn,...) check(fn(__VA_ARGS__),#fn)
static int attribute(CUdevice dev,CUdevice_attribute id) {
    int v=0;
    CUDA_OK(cuDeviceGetAttribute,&v,id,dev);
    return v;
}

#include "trace_green.hpp"

static constexpr char ptx[]=R"PTX(.version 8.0
.target sm_89
.address_size 64
.visible .entry check_partition(.param .u64 out, .param .u32 seed) {
  .reg .b32 %r<10>;
  .reg .b64 %a<4>;
  .reg .f32 %f<3>;
  ld.param.u64 %a0,[out];
  ld.param.u32 %r0,[seed];
  mov.u32 %r1,%ctaid.x;
  mov.u32 %r2,%tid.x;
  mad.lo.u32 %r3,%r1,32,%r2;
  mov.u32 %r4,%smid;
  add.u32 %r5,%r3,%r0;
  cvt.rn.f32.u32 %f0,%r5;
  fma.rn.f32 %f1,%f0,0f3fc00000,0fc0800000;
  mov.b32 %r6,%f1;
  mov.u32 %r7,%smid;
  mul.wide.u32 %a1,%r3,16;
  add.u64 %a2,%a0,%a1;
  st.global.v4.u32 [%a2],{%r3,%r4,%r7,%r6};
  ret;
}
)PTX";

struct Sample { unsigned index, entry, exit; float value; };
static_assert(sizeof(Sample)==16);
#include "green_math.hpp"
#include "bound_probe.hpp"
static void sample(CUfunction fn,CUdeviceptr mem,CUstream stream,int part,uint32_t cid,unsigned seed) {
    const unsigned blocks=(part<0 || part>=100)?2048u:256u;
    std::vector<Sample> out(blocks*32);
    const size_t bytes=out.size()*sizeof(Sample);
    CUDA_OK(cuMemsetD32Async,mem,0xffffffff,bytes/4,stream);
    void* args[]={&mem,&seed};
    CUDA_OK(cuLaunchKernel,fn,blocks,1,1,32,1,1,0,stream,args,nullptr);
    CUDA_OK(cuStreamSynchronize,stream);
    CUDA_OK(cuMemcpyDtoH,out.data(),mem,bytes);
    unsigned bad=0,idx=0,moved=0;
    std::map<unsigned,unsigned> counts;
    for(unsigned i=0;i<out.size();++i) {
        const auto& s=out[i];
        ++counts[s.entry];
        moved+=s.entry!=s.exit;
        idx+=s.index!=i;
        bad+=s.value!=float((int(i+seed)*3-8)*0.5);
    }
    std::printf("{\"partition\":%d,\"context\":%u,\"seed\":%u,\"threads\":%zu,\"errors\":%u,\"index_errors\":%u,\"migrations\":%u,\"hist\":[",
                part,cid,seed,out.size(),bad,idx,moved);
    bool first=true;
    for(auto& pair:counts) {
        std::printf("%s[%u,%u]",first?"":",",pair.first,pair.second);
        first=false;
    }
    std::puts("]}");
    if (bad || idx || counts.count(0xffffffffu)) throw std::runtime_error("output mismatch");
}

static void exercise(CUdevice dev, std::vector<CUdevResource>& parts, const std::string& mode, const char* subdir) {
    CUcontext primary{};
    CUDA_OK(cuDevicePrimaryCtxRetain,&primary,dev);
    CUDA_OK(cuCtxSetCurrent,primary);
    CUmodule module{};
    CUfunction fn{};
    CUdeviceptr mem{};
    CUDA_OK(cuModuleLoadData,&module,ptx);
    CUDA_OK(cuModuleGetFunction,&fn,module,"check_partition");
    MathFiles files;
    CUmodule math_module{};
    CUfunction math_fn{};
#ifdef AD102_BOUND
    CUmodule observer{};
    CUfunction read_label{};
    if(mode=="bound") {
        CUDA_OK(cuModuleLoadData,&observer,affinity_image);
        CUDA_OK(cuModuleGetFunction,&read_label,observer,"observe");
    }
#endif
    const bool arithmetic=mode=="math" || mode=="precision";
    if (arithmetic) {
        files.open(subdir);
        const auto code=make_math_ptx(mode=="precision");
        CUDA_OK(cuModuleLoadData,&math_module,code.c_str());
        CUDA_OK(cuModuleGetFunction,&math_fn,math_module,"partition_math");
    }
    CUDA_OK(cuMemAlloc,&mem,2048*32*sizeof(Sample));
    sample(fn,mem,nullptr,-1,0,19);
    // In the pooled control the split outputs get distinct, nonzero six-bit
    // membership patterns. Each launch uses all resources with one bit set.
    const bool pooled=mode=="pooled";
    for (int step=0;step<(pooled?6:int(parts.size()));++step) {
        const int i=pooled?100+step:(mode=="reverse"?int(parts.size())-1-step:step);
        std::vector<CUdevResource> selected;
        if (pooled) {
            for (unsigned p=0; p<parts.size(); ++p) {
                const unsigned label=1+(17*p+5)%63;
                if (label & (1u<<step)) selected.push_back(parts[p]);
            }
        } else selected.push_back(parts[i]);
        CUdevResourceDesc desc{};
        CUgreenCtx green{};
        CUstream stream{};
        CUcontext view{};
        CUDA_OK(cuDevResourceGenerateDesc,&desc,selected.data(),unsigned(selected.size()));
        CUDA_OK(cuGreenCtxCreate,&green,desc,dev,CU_GREEN_CTX_DEFAULT_STREAM);
        CUDA_OK(cuCtxFromGreenCtx,&view,green);
        uint32_t cid=trace::context_id(view);
        CUDA_OK(cuGreenCtxStreamCreate,&stream,green,CU_STREAM_NON_BLOCKING,0);
        CUdevResource current{};
        CUDA_OK(cuStreamGetDevResource,stream,&current,CU_DEV_RESOURCE_TYPE_SM);
        if(current.sm.smCount!=2*selected.size()) throw std::runtime_error("unexpected stream SM count");
        sample(fn,mem,stream,i,cid,100+step);
#ifdef AD102_BOUND
        if (mode=="bound") measure_label(read_label,mem,stream,unsigned(i),cid);
#endif
        if (arithmetic) files.launch(math_fn,mem,stream,unsigned(i));
        CUDA_OK(cuStreamDestroy,stream);
        CUDA_OK(cuGreenCtxDestroy,green);
    }
    sample(fn,mem,nullptr,-2,0,71);
    CUDA_OK(cuMemFree,mem);
    if (math_module) CUDA_OK(cuModuleUnload,math_module);
#ifdef AD102_BOUND
    if (observer) CUDA_OK(cuModuleUnload,observer);
#endif
    CUDA_OK(cuModuleUnload,module);
    CUDA_OK(cuCtxSetCurrent,nullptr);
    CUDA_OK(cuDevicePrimaryCtxRelease,dev);
    trace::finish();
}

int main(int argc, char** argv) try {
    if (argc<4 || argc>5) return 2;
    if (std::strcmp(argv[3],"66") && std::strcmp(argv[3],"68")) return 2;
    const int expected=std::atoi(argv[3]);
    const std::string mode(argv[1]);
    const bool arithmetic=mode=="math" || mode=="precision";
    if (arithmetic!=(argc==5)) return 2;
    bool bound=false;
#ifdef AD102_BOUND
    bound=(mode=="bound");
#endif
    if (mode!="info" && mode!="plain" && mode!="trace" && mode!="reverse" && mode!="pooled" && !arithmetic && !bound) return 2;
    if (mode=="trace" || mode=="reverse" || mode=="pooled" || arithmetic || bound) {
        wchar_t path[4096]{};
        DWORD chars=GetFullPathNameW(L"references/downloads/cuda-13.5.76/bin/x86_64/cupti64_13.dll",4096,path,nullptr);
        if (!chars || chars>=4096) return 3;
        trace::start(path);
    }
    CUDA_OK(cuInit,0);
    CUdevice dev;
    CUDA_OK(cuDeviceGetByPCIBusId,&dev,argv[2]);
    int version=0;
    CUDA_OK(cuDriverGetVersion,&version);
    int n=attribute(dev,CU_DEVICE_ATTRIBUTE_MULTIPROCESSOR_COUNT);
    int arch=10*attribute(dev,CU_DEVICE_ATTRIBUTE_COMPUTE_CAPABILITY_MAJOR)+attribute(dev,CU_DEVICE_ATTRIBUTE_COMPUTE_CAPABILITY_MINOR);
    if (n!=expected || arch!=89) throw std::runtime_error("unexpected SM count or architecture");
    int domains=-1, width=-1;
    auto drc=cuDeviceGetAttribute(&domains,CU_DEVICE_ATTRIBUTE_LOCALITY_DOMAIN_COUNT,dev);
    auto wrc=cuDeviceGetAttribute(&width,CU_DEVICE_ATTRIBUTE_LOCALITY_DOMAIN_MULTIPROCESSOR_COUNT,dev);
    std::printf("{\"driver_api\":%d,\"sm\":%d,\"cc\":%d,\"domains\":%d,\"domains_rc\":%d,\"domain_width\":%d,\"width_rc\":%d}\n",version,n,arch,domains,int(drc),width,int(wrc));
    CUdevResource initial{};
    CUDA_OK(cuDeviceGetDevResource,dev,&initial,CU_DEV_RESOURCE_TYPE_SM);
    auto sm=initial.sm;
    std::printf("{\"sm_count\":%u,\"min_sm\":%u,\"alignment\":%u,\"flags\":%u}\n",sm.smCount,sm.minSmPartitionSize,sm.smCoscheduledAlignment,sm.flags);
    unsigned count=0;
    CUDA_OK(cuDevSmResourceSplitByCount,nullptr,&count,&initial,nullptr,0,2);
    std::printf("{\"count\":%u}\n",count);
    if (count!=unsigned(expected/2) || sm.smCount!=unsigned(expected) || sm.smCoscheduledAlignment!=2) return 4;
    std::vector<CUdevResource> parts(count);
    CUdevResource tail{};
    CUDA_OK(cuDevSmResourceSplitByCount,parts.data(),&count,&initial,&tail,0,2);
    if (count!=unsigned(expected/2)) return 5;
    for (const auto& r:parts)
        if (r.sm.smCount!=2 || r.sm.smCoscheduledAlignment!=2) return 6;
    std::printf("{\"split\":%u,\"sm_each\":%u,\"alignment_each\":%u}\n",count,parts[0].sm.smCount,parts[0].sm.smCoscheduledAlignment);
    if(mode!="info") exercise(dev,parts,mode,argc==5?argv[4]:nullptr);
    return 0;
} catch(const std::exception &e) {
    std::fprintf(stderr,"%s\n",e.what()); return 1;
}
