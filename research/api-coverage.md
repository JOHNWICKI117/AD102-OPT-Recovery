# Windows 公开接口能验证哪些 GPU 拓扑和 ReBAR 信息

**结论**　截至本轮文档核查，未找到适用于 Windows GeForce AD102 的公开用户态接口，可直接列出每个物理 GPC 的 TPC 屏蔽位、七组原始数组或 SM 到物理 TPC 的完整映射。最接近的是 CUPTI 的逻辑 TPC 分配和 Nsight 的硬件实例统计。它们无法裁决 GPC5/6/7 与截图 GPC6/7/8 的差异。本轮只查资料，未执行任何 GPU 采集。[来源及固定头文件哈希](../references/api-coverage.json)

**后续实测**　同一块 AD102 的两次跨接口采集都得到 33 个 Shader SubPipe、66 个 CUDA SM 和 66 个 Vulkan SM。这个组合说明不能把本卡的 SubPipe 返回值作为 SM 数。下表第一行描述文档，而测量结果保留原值，见[第一次采集](../experiments/consensus-v2.json)与[第二次采集](../experiments/consensus-v2-repeat.json)。

## 逐项核查

| 接口或工具 | 可以得到 | 推断边界 |
|---|---|---|
| [NVAPI 公共头](https://github.com/NVIDIA/nvapi/blob/51e5aae4bc40c3ccd3fb7d4dfd94256e7bfc496e/nvapi.h#L1785-L1831)与[信息结构](https://github.com/NVIDIA/nvapi/blob/51e5aae4bc40c3ccd3fb7d4dfd94256e7bfc496e/nvapi.h#L4469-L4478) | 新架构的 Shader SubPipe 数对应 SM 数。另有 GPU 核心、光追核心与 Tensor 核心总量 | [公开函数表](https://github.com/NVIDIA/nvapi/blob/51e5aae4bc40c3ccd3fb7d4dfd94256e7bfc496e/nvapi_interface.h)未见按 GPC 返回 TPC 掩码的入口。总数是驱动报告值，不能验证每个核心正常工作 |
| [CUDA deviceQuery](https://github.com/NVIDIA/cuda-samples/blob/master/cpp/1_Utilities/deviceQuery/deviceQuery.cpp) 与 [PTX](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html) | SM 数、按架构换算的核心数、执行瞬间的 `%smid` 及编号上界 `%nsmid` | SM 编号可不连续，抢占后可能变化。不得以最大 ID 加一计算活跃数，也不能以 ID 除二断定物理 TPC |
| [CUDA SM 资源](https://docs.nvidia.com/cuda/cuda-driver-api/cuda_driver_api/structCUdevSmResource.html) 与 [CUPTI GreenContext2](https://docs.nvidia.com/cupti/api/structCUpti__ActivityGreenContext2.html) | `smCoscheduledAlignment` 给出同 GPC 共同调度的粒度。活动记录含 `numTpcs` 和 `logicalTpcMask` | 只代表该上下文获分配的逻辑 TPC。未分配、物理关闭、保护性禁用三者无法从这里区分。是否支持还取决于本机工具包与设备 |
| [Nsight Compute](https://docs.nvidia.com/nsight-compute/ProfilingGuide/) | 指标可按 GPC、TPC 等统计单元命名。原始计数器可汇总为总值和平均值 | 若同一批次同一原始计数器明确提供全实例总和与均值，均值非零时可用两者比值估算纳入统计的实例数。先核对作用域、采样、复用和舍入。此为待验证推断，无具体物理行号。[旧 CUPTI Event API](https://docs.nvidia.com/cupti/api/group__CUPTI__RESULT__API.html) 不适用于此架构 |
| [Vulkan SM 扩展](https://docs.vulkan.org/refpages/latest/refpages/source/VK_NV_shader_sm_builtins.html)、[属性](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceShaderSMBuiltinsPropertiesNV.html) | 扩展可用时能查询 `shaderSMCount`、`shaderWarpsPerSM`。着色器可观察 `SMIDNV`、`WarpIDNV` | 无物理 GPC/TPC 字段。与 CUDA 编号空间是否一致须单独验证。[子组分区扩展](https://docs.vulkan.org/refpages/latest/refpages/source/VK_NV_shader_subgroup_partitioned.html) 只定义子组操作 |
| [D3D12 OPTIONS1](https://learn.microsoft.com/en-us/windows/win32/api/d3d12/ns-d3d12-d3d12_feature_data_d3d12_options1)、[NVAPI 图形能力](https://github.com/NVIDIA/nvapi/blob/51e5aae4bc40c3ccd3fb7d4dfd94256e7bfc496e/nvapi.h#L17061-L17072)、[NGX](https://docs.nvidia.com/ngx/latest/ngx-release-notes/overview.html) | SIMD lane 总量、SM 版本或 AI 功能 | 这三类信息都没有描述物理拓扑。SM 版本与 SM 数量需分开记 |
| [NVIDIA 健康字段](https://docs.nvidia.com/deploy/nvidia-smi/)、[Xid 目录](https://docs.nvidia.com/deploy/xid-errors/620/analyzing-xid-catalog.html) | 支持时有 TPC 是否等待修复的标志。已有错误日志若明确附 GPC/TPC/SM 字段，可辅助定位异常 | 仅被动分析已有材料，不能假定 Windows GeForce 会提供这些字段。日志中从未出现的单元仍属未知 |

开源 [vulkaninfo](https://github.com/KhronosGroup/Vulkan-Tools/blob/main/vulkaninfo/vulkaninfo.md) 适合作为后续属性交叉检查的参考，不能保证每个设备都公开同样的扩展。多显卡时优先通过 [PCI 扩展](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDevicePCIBusInfoPropertiesEXT.html) 对齐域、总线、设备和功能号。不同 API 的 GPU 序号不可直接对应。

## ReBAR 的证据层次

1. **驱动状态**　NVIDIA 在[官方说明](https://www.nvidia.com/en-us/geforce/news/geforce-rtx-30-series-resizable-bar-support/)中把控制面板系统信息里的 Resizable BAR 列为核对入口。该值是驱动视角的启用状态。它不提供每个 PCIe 配置位。
2. **当前窗口**　[NVML](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlDeviceQueries.html) 的 `nvmlDeviceGetBAR1MemoryInfo` 提供 BAR1 总量、已用和可用值。若驱动不支持，应保留原始错误。Windows 的[设备资源关联](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-pnpallocatedresource)与[内存区间](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-devicememoryaddress)可交叉核对分配范围。后者没有直接给 BAR 序号，不宜把任意最大区间直接定为 BAR1。
3. **应用侧旁证**　[微软 OPTIONS16](https://microsoft.github.io/DirectX-Specs/d3d/D3D12GPUUploadHeaps.html) 提供 `GPUUploadHeapSupported`。按 [NVIDIA 对桌面独显的说明](https://developer.nvidia.com/blog/optimizing-dx12-resource-uploads-to-the-gpu-using-gpu-upload-heaps/)，支持 GPU 上传堆要求全部显存对 CPU 可见。查询成功且为真可作正向证据。查询失败、返回假或运行时过旧不能独立判定 BIOS 设置。[Vulkan 内存属性](https://docs.vulkan.org/spec/latest/chapters/memory.html) 可关联同时支持 DEVICE_LOCAL 和 HOST_VISIBLE 的内存类型及堆容量，堆容量也不能直接当作 BAR1 大小。
4. **启动阶段差异**　[WDDM 可在固件初始化后重新协商 BAR](https://learn.microsoft.com/en-us/windows/hardware/drivers/display/resizable-bar-support)。截图 256 MiB 只能表明那一次扫描报告的窗口。比较应保存同一张卡、同一启动轮次、相近采样时刻的驱动状态、窗口容量和应用能力，分别注明来源。

## 研究优先级

先复用已采集的同卡枚举和系统资源记录。若要补充证据，可优先核对控制面板与 D3D12 上传堆支持情况。Vulkan 可独立检查逻辑 SM 总数。未获同轮物理掩码前，禁止用逻辑 ID、性能计数或 ReBAR 状态填补物理行号。
