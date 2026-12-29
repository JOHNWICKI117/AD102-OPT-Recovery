// One nonuniform 16x8x16 product per warp plus two separate FMA paths.
// CPU oracles live in benchmarks/partition_math.py and benchmarks/precision_cases.py.
#pragma once
static std::string make_math_ptx(bool precision) {
    std::string code=R"PTX(.version 8.0
.target sm_89
.address_size 64
.visible .entry partition_math(.param .u64 inbuf, .param .u64 outbuf, .param .u32 part) {
 .reg .b32 %a<4>,%b<2>,%packed,%bias;
 .reg .u32 %lane,%block,%idx,%sm0,%sm1,%part;
 .reg .f32 %x,%fma,%d<4>,%zero;
 .reg .u64 %p,%q,%off;
 ld.param.u64 %p,[inbuf];
 ld.param.u64 %q,[outbuf];
 ld.param.u32 %part,[part];
 mov.u32 %block,%ctaid.x;
 mov.u32 %lane,%tid.x;
 mad.lo.u32 %idx,%block,32,%lane;
 mov.u32 %sm0,%smid;
 mul.wide.u32 %off,%idx,32;
 add.u64 %p,%p,%off;
 ld.global.v4.b32 {%a0,%a1,%a2,%a3},[%p];
 ld.global.v2.b32 {%b0,%b1},[%p+16];
 ld.global.f32 %x,[%p+24];
 mov.b32 %bias,0xb8003800;
 fma.rn.f16x2 %packed,%a0,%b0,%bias;
)PTX";
    // Reuse the temporary before setting it to zero for the MMA accumulator.
    if (precision) {
        code+=" ld.global.f32 %zero,[%p+28];\n"
              " fma.rn.f32 %fma,%x,0f3fc00000,%zero;\n";
    } else {
        code+=" fma.rn.f32 %fma,%x,0f3fc00000,0fc0800000;\n";
    }
    code+=R"PTX( mov.f32 %zero,0f00000000;
 mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32 {%d0,%d1,%d2,%d3}, {%a0,%a1,%a2,%a3}, {%b0,%b1}, {%zero,%zero,%zero,%zero};
 mov.u32 %sm1,%smid;
 mul.wide.u32 %off,%idx,40;
 add.u64 %q,%q,%off;
 st.global.v2.f32 [%q],{%d0,%d1};
 st.global.v2.f32 [%q+8],{%d2,%d3};
 st.global.f32 [%q+16],%fma;
 st.global.b32 [%q+20],%packed;
 st.global.v2.u32 [%q+24],{%idx,%sm0};
 st.global.v2.u32 [%q+32],{%sm1,%part};
 ret;
}
)PTX";
    return code;
}

struct MathFiles {
    std::FILE *src=nullptr, *dst=nullptr;
    ~MathFiles() { if(src) std::fclose(src); if(dst) std::fclose(dst); }
    void open(const char* subdir) {
        const std::string rel(subdir);
        const std::string prefix="dumps/green-";
        if(rel.compare(0,prefix.size(),prefix) || rel.size()<=prefix.size() ||
           rel.find_first_not_of("0123456789-",prefix.size())!=std::string::npos)
            throw std::runtime_error("invalid measurement folder");
        if(fopen_s(&src,(rel+"/input.bin").c_str(),"rb") ||
           fopen_s(&dst,(rel+"/output.bin").c_str(),"wbx"))
            throw std::runtime_error("measurement I/O");
    }
    void launch(CUfunction fn, CUdeviceptr mem, CUstream stream, unsigned part) {
        constexpr unsigned lanes=256*32, input_size=lanes*32, output_size=lanes*40;
        static_assert(input_size+output_size<=2048*32*sizeof(Sample));
        std::vector<uint8_t> input(input_size), output(output_size);
        if(std::fread(input.data(),1,input_size,src)!=input_size)
            throw std::runtime_error("short input");
        CUdeviceptr result=mem+input_size;
        CUDA_OK(cuMemcpyHtoD,mem,input.data(),input_size);
        CUDA_OK(cuCtxSynchronize);
        CUDA_OK(cuMemsetD32Async,result,0xffffffff,output_size/4,stream);
        void* args[]={&mem,&result,&part};
        CUDA_OK(cuLaunchKernel,fn,256,1,1,32,1,1,0,stream,args,nullptr);
        CUDA_OK(cuStreamSynchronize,stream);
        CUDA_OK(cuMemcpyDtoH,output.data(),result,output_size);
        if(std::fwrite(output.data(),1,output_size,dst)!=output_size)
            throw std::runtime_error("short output");
    }
};
