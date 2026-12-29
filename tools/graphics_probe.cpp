// User-mode inventory only. Uses installed OS graphics libraries, no device configuration.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define VK_NO_PROTOTYPES
#include <windows.h>
#include <dxgi1_4.h>
#include <d3d12.h>
#include <wrl/client.h>
#include <vulkan_core.h>
#include <vector>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <string>
using Microsoft::WRL::ComPtr;
#ifdef LOCAL_AGILITY
extern "C" {
    __declspec(dllexport) extern const UINT D3D12SDKVersion=614;
    __declspec(dllexport) extern const char* D3D12SDKPath=".\\D3D12\\";
}
#endif

static bool has(const std::vector<VkExtensionProperties>& xs, const char* key) {
    for (const auto& x : xs) if (std::strcmp(x.extensionName,key)==0) return true;
    return false;
}
// Classify the loaded core by its actual full path. Never export the host path.
static const char* core_source(){
    const auto m=GetModuleHandleW(L"D3D12Core.dll");
    if (!m) return "unknown";
    wchar_t core[MAX_PATH]{}, exe[MAX_PATH]{}, sys[MAX_PATH]{};
    const auto a=GetModuleFileNameW(m,core,MAX_PATH);
    const auto b=GetModuleFileNameW(nullptr,exe,MAX_PATH);
    const auto c=GetSystemDirectoryW(sys,MAX_PATH);
    if (!a || !b || !c || a>=MAX_PATH || b>=MAX_PATH || c>=MAX_PATH) return "unknown";
    const auto folder=std::wstring(exe).substr(0,std::wstring(exe).find_last_of(L'\\'));
    if (!_wcsicmp(core,(folder+L"\\D3D12\\D3D12Core.dll").c_str())) return "app";
    if (!_wcsicmp(core,(std::wstring(sys)+L"\\D3D12Core.dll").c_str())) return "system";
    return "unknown";
}
static int dx_info(const VkPhysicalDeviceIDProperties& id, uint32_t vendor, uint32_t device) {
    if (!id.deviceLUIDValid) return 0;
    LUID luid{};
    static_assert(sizeof(luid)==VK_LUID_SIZE, "LUID layout");
    std::memcpy(&luid,id.deviceLUID,sizeof(luid));
    ComPtr<IDXGIFactory4> factory;
    if (FAILED(CreateDXGIFactory1(IID_PPV_ARGS(&factory)))) return 0;
    ComPtr<IDXGIAdapter1> adapter;
    if (FAILED(factory->EnumAdapterByLuid(luid,IID_PPV_ARGS(&adapter)))) return 0;
    DXGI_ADAPTER_DESC1 d{};
    if (FAILED(adapter->GetDesc1(&d)) || vendor!=d.VendorId || device!=d.DeviceId) return 0;
    std::printf(",\"dxgi_subsys\":\"%08X\",\"dxgi_rev\":%u,\"dxgi_vram_bytes\":%llu",
        d.SubSysId,d.Revision,static_cast<unsigned long long>(d.DedicatedVideoMemory));
    ComPtr<ID3D12Device> d3d;
    HRESULT hr=D3D12CreateDevice(adapter.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d3d));
    std::printf(",\"d3d_create\":\"%08lX\"",static_cast<unsigned long>(hr));
    if (SUCCEEDED(hr)) {
        std::printf(",\"d3d_core\":\"%s\",\"d3d_node_count\":%u",core_source(),d3d->GetNodeCount());
        D3D12_FEATURE_DATA_D3D12_OPTIONS16 opts{};
        hr=d3d->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS16,&opts,sizeof(opts));
        std::printf(",\"options16\":\"%08lX\",\"gpu_upload_heaps\":%s",static_cast<unsigned long>(hr),
            SUCCEEDED(hr)?(opts.GPUUploadHeapSupported?"true":"false"):"null");
        D3D12_FEATURE_DATA_D3D12_OPTIONS1 basic{};
        if (SUCCEEDED(d3d->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS1,&basic,sizeof(basic))))
            std::printf(",\"d3d_total_lanes\":%u,\"d3d_min_wave\":%u,\"d3d_max_wave\":%u",
                basic.TotalLaneCount,basic.WaveLaneCountMin,basic.WaveLaneCountMax);
    }
    return 1;
}

int main(){
    HMODULE dll=LoadLibraryExW(L"vulkan-1.dll",nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);
    if(!dll) return 2;
    // GetProcAddress conversions are constrained to Khronos function types.
#pragma warning(push)
#pragma warning(disable:4191)
#define LOAD(name) auto name=reinterpret_cast<PFN_##name>(GetProcAddress(dll,#name)); if(!name) return 3
    LOAD(vkCreateInstance);
    LOAD(vkDestroyInstance);
    LOAD(vkEnumeratePhysicalDevices);
    LOAD(vkGetPhysicalDeviceProperties2);
    LOAD(vkGetPhysicalDeviceMemoryProperties);
    LOAD(vkEnumerateDeviceExtensionProperties);
#pragma warning(pop)
    VkApplicationInfo app{};
    app.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO;
    app.pApplicationName="AD102 Inventory";app.apiVersion=VK_API_VERSION_1_1;
    VkInstanceCreateInfo ci{};
    ci.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;ci.pApplicationInfo=&app;
    VkInstance inst=VK_NULL_HANDLE;
    if (vkCreateInstance(&ci,nullptr,&inst)!=VK_SUCCESS) return 4;
    struct Guard {VkInstance instance; PFN_vkDestroyInstance destroy;
        ~Guard(){destroy(instance,nullptr);} } guard{inst,vkDestroyInstance};
    uint32_t n=0;
    if (vkEnumeratePhysicalDevices(inst,&n,nullptr)!=VK_SUCCESS || n==0 || n>128) return 5;
    std::vector<VkPhysicalDevice> devs(n);
    if (vkEnumeratePhysicalDevices(inst,&n,devs.data())!=VK_SUCCESS) return 6;
    for (uint32_t i=0;i<n;i++){
        const auto dev=devs[i]; uint32_t cnt=0;
        if(vkEnumerateDeviceExtensionProperties(dev,nullptr,&cnt,nullptr)!=VK_SUCCESS || cnt>65536) return 7;
        std::vector<VkExtensionProperties> xs(cnt);
        if(vkEnumerateDeviceExtensionProperties(dev,nullptr,&cnt,xs.data())!=VK_SUCCESS) return 8;
        VkPhysicalDeviceProperties2 props{};props.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
        VkPhysicalDeviceIDProperties id{};id.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ID_PROPERTIES;
        props.pNext=&id;
        VkPhysicalDeviceShaderSMBuiltinsPropertiesNV sm{};sm.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_SM_BUILTINS_PROPERTIES_NV;
        VkPhysicalDevicePCIBusInfoPropertiesEXT pci{};pci.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PCI_BUS_INFO_PROPERTIES_EXT;
        const bool sm_ext=has(xs,"VK_NV_shader_sm_builtins"), pci_ext=has(xs,"VK_EXT_pci_bus_info");
        if(sm_ext){sm.pNext=props.pNext;props.pNext=&sm;}
        if(pci_ext){pci.pNext=props.pNext;props.pNext=&pci;}
        vkGetPhysicalDeviceProperties2(dev,&props);
        const auto& p=props.properties;
        if (p.vendorID!=0x10de) continue;
        std::printf("{\"vendor\":\"%04X\",\"device\":\"%04X\",\"vk_api\":\"%u.%u.%u\"",
            p.vendorID,p.deviceID,VK_API_VERSION_MAJOR(p.apiVersion),VK_API_VERSION_MINOR(p.apiVersion),VK_API_VERSION_PATCH(p.apiVersion));
        if (sm_ext) std::printf(",\"vk_sm_count\":%u,\"vk_warps_per_sm\":%u",sm.shaderSMCount,sm.shaderWarpsPerSM);
        if (pci_ext) std::printf(",\"bdf\":\"%04X:%02X:%02X.%u\"",pci.pciDomain,pci.pciBus,pci.pciDevice,pci.pciFunction);
        if (id.deviceLUIDValid){
            std::printf(",\"vk_node_mask\":%u",id.deviceNodeMask);
            std::printf(",\"local_luid\":\"");
            for (auto octet:id.deviceLUID) std::printf("%02X",unsigned(octet));
            std::printf("\"");
        }
        const int dx=dx_info(id,p.vendorID,p.deviceID);
        std::printf(",\"dxgi_matched\":%s,\"local_heaps\":[",dx?"true":"false");
        VkPhysicalDeviceMemoryProperties mem{};
        vkGetPhysicalDeviceMemoryProperties(dev,&mem);
        bool first=true;
        for(uint32_t j=0;j<mem.memoryHeapCount && j<VK_MAX_MEMORY_HEAPS;j++){
            const auto& heap=mem.memoryHeaps[j];
            if(!(heap.flags & VK_MEMORY_HEAP_DEVICE_LOCAL_BIT)) continue;
            bool visible=false;
            const auto both=VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT|VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT;
            for(uint32_t k=0;k<mem.memoryTypeCount && k<VK_MAX_MEMORY_TYPES;k++)
                if(mem.memoryTypes[k].heapIndex==j && (mem.memoryTypes[k].propertyFlags&both)==both) visible=true;
            std::printf("%s{\"bytes\":%llu,\"host_visible_type\":%s}",first?"":",",
                static_cast<unsigned long long>(heap.size),visible?"true":"false");
            first=false;
        }
        std::printf("]}\n");
    }
    return 0;
}
