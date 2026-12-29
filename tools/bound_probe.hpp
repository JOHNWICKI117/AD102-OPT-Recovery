// Only enabled for the freshly assembled, digest-checked observation CUBIN.
#pragma once
#ifdef AD102_BOUND
#include <affinity_image.inc>
struct Observation { unsigned index, sm0, label, sm1; };
static_assert(sizeof(Observation)==16);

static void measure_label(CUfunction fn, CUdeviceptr mem, CUstream stream, unsigned part, unsigned context) {
    constexpr unsigned blocks=256, threads=blocks*32;
    std::vector<Observation> output(threads);
    CUDA_OK(cuMemsetD32Async,mem,0xffffffff,threads*4,stream);
    void* args[]={&mem};
    CUDA_OK(cuLaunchKernel,fn,blocks,1,1,32,1,1,0,stream,args,nullptr);
    CUDA_OK(cuStreamSynchronize,stream);
    CUDA_OK(cuMemcpyDtoH,output.data(),mem,output.size()*sizeof(Observation));
    std::map<unsigned,unsigned> counts;
    const unsigned label=output[0].label;
    for(unsigned i=0;i<threads;++i) {
        const auto& r=output[i];
        if(r.index!=i || r.sm0!=r.sm1 || r.sm0==0xffffffffu || r.label!=label ||
           r.label==0xffffffffu || output[i/32*32].sm0!=r.sm0)
            throw std::runtime_error("affinity measurement disagrees within one allocation");
        ++counts[r.sm0];
    }
    if(counts.size()!=2) throw std::runtime_error("expected two scheduled SMs");
    std::printf("{\"bound\":%u,\"context\":%u,\"label\":%u,\"threads\":%u,\"sm_per_block\":[",
        part,context,label,threads);
    for(unsigned i=0;i<blocks;++i) std::printf("%s%u",i?",":"",output[i*32].sm0);
    std::puts("]}");
}
#endif
