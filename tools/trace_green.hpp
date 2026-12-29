// CUPTI activity trace for our own process only. No performance counter subscription.
#pragma once
#include <cupti_activity.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <stdexcept>
#include <vector>
#include <malloc.h>

namespace trace {
static HMODULE mod=nullptr;
#define DECLARE(f) static decltype(&f) api_##f=nullptr
DECLARE(cuptiActivityRegisterCallbacks);
DECLARE(cuptiActivityEnable);
DECLARE(cuptiActivityDisable);
DECLARE(cuptiActivityFlushAll);
DECLARE(cuptiGetContextId);
DECLARE(cuptiActivityGetNextRecord);
DECLARE(cuptiActivityGetNumDroppedRecords);
#undef DECLARE

static std::mutex lock;
static std::vector<CUpti_ActivityGreenContext3> activities;
static size_t dropped=0, errors=0;
static void check_result(CUptiResult code, const char* fn) {
    if (code!=CUPTI_SUCCESS) {
        std::fprintf(stderr,"%s code=%d\n",fn,int(code));
        throw std::runtime_error("CUPTI call failed");
    }
}
#define TRACE_OK(f, ...) check_result(api_##f(__VA_ARGS__),#f)
static void CUPTIAPI request(uint8_t** buffer, size_t* size, size_t* max) {
    *size=256*1024;
    *buffer=static_cast<uint8_t*>(_aligned_malloc(*size,16));
    if (!*buffer) *size=0;
    *max=0;
}
static void CUPTIAPI complete(CUcontext ctx, uint32_t stream, uint8_t* buf, size_t, size_t valid) {
    std::lock_guard<std::mutex> hold(lock);
    CUpti_Activity* record=nullptr;
    while (valid) {
        CUptiResult rc=api_cuptiActivityGetNextRecord(buf,valid,&record);
        if (rc==CUPTI_ERROR_MAX_LIMIT_REACHED) break;
        if (rc!=CUPTI_SUCCESS || !record) { ++errors; break; }
        if (record->kind==CUPTI_ACTIVITY_KIND_GREEN_CONTEXT) {
            if (activities.size()>=128) { ++errors; break; }
            CUpti_ActivityGreenContext3 rec{};
            std::memcpy(&rec,record,sizeof(rec));
            activities.push_back(rec);
        }
    }
    size_t missing=0;
    if (api_cuptiActivityGetNumDroppedRecords(ctx,stream,&missing)!=CUPTI_SUCCESS) ++errors;
    dropped+=missing;
    _aligned_free(buf);
}
static void start(const wchar_t* dll) {
    mod=LoadLibraryExW(dll,nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!mod) throw std::runtime_error("CUPTI library unavailable");
#define GET(f) do { FARPROC p=GetProcAddress(mod,#f); if(!p) throw std::runtime_error(#f); \
                    static_assert(sizeof(p)==sizeof(api_##f)); std::memcpy(&api_##f,&p,sizeof(p)); } while(0)
    GET(cuptiActivityRegisterCallbacks);
    GET(cuptiActivityEnable);
    GET(cuptiActivityDisable);
    GET(cuptiActivityFlushAll);
    GET(cuptiGetContextId);
    GET(cuptiActivityGetNextRecord);
    GET(cuptiActivityGetNumDroppedRecords);
#undef GET
    activities.reserve(128);
    TRACE_OK(cuptiActivityRegisterCallbacks,request,complete);
    TRACE_OK(cuptiActivityEnable,CUPTI_ACTIVITY_KIND_GREEN_CONTEXT);
}
static uint32_t context_id(CUcontext context) {
    uint32_t id=0;
    if (mod) { TRACE_OK(cuptiGetContextId,context,&id); }
    return id;
}
static void finish() {
    if(!mod) return;
    TRACE_OK(cuptiActivityFlushAll,0);
    TRACE_OK(cuptiActivityDisable,CUPTI_ACTIVITY_KIND_GREEN_CONTEXT);
    std::lock_guard<std::mutex> hold(lock);
    for(const auto& rec:activities) {
        if (rec.logicalTpcMaskSize>32) throw std::runtime_error("invalid mask size");
        std::printf("{\"activity\":%u,\"tpcs\":%u,\"sms\":%u,\"logical_mask\":[",
            rec.contextId,rec.numTpcs,unsigned(rec.numMultiprocessors));
        for (unsigned k=0;k<rec.logicalTpcMaskSize;++k)
            std::printf("%s%u",k?",":"",rec.logicalTpcMask[k]);
        std::puts("]}");
    }
    std::printf("{\"records\":%zu,\"dropped\":%zu,\"errors\":%zu}\n",activities.size(),dropped,errors);
}
#undef TRACE_OK
}
