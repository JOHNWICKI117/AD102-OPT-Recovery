# GSP 固件包与驱动如何记录 GPU 拓扑

## 本机证据

2026-12-29，Windows 报告一张 NVIDIA GeForce RTX 4070 Ti SUPER，驱动 621.24。只读查询服务映像路径定位到 NVIDIA 显示驱动包。两次清单的 6 个文件 SHA-256 全部相同，包含下列固件、两份 ucodes、驱动和 INF。第二次增加了包内版本读取。[首次快照](../references/firmware-first.json) · [含版本的复测快照](../references/firmware-second.json) · [采集脚本](../tools/gsp_inventory.py)

| 文件 | 字节数 | 外层 ELF64 小端节数 | 包内 .fwversion | 架构线索 |
|---|---:|---:|---|---|
| gsp_ga10x.bin | 18,282,648 | 19 | 620.73.02 | 节名含 `.fwsignature_ad10x`、`.fwsignature_ga10x` 等 |
| gsp_tu10x.bin | 16,696,208 | 10 | 620.73.02 | 节名含 `.fwsignature_tu10x`、`.fwsignature_tu11x`、`.fwsignature_ga100` |

**本次未确认 GSP 运行状态。** 本机 `nvidia-smi -q -x` 的 GSP 版本是 `N/A`，`gsp.mode.current` 和 `gsp.mode.default` 均为 `[N/A]`。按 [NVIDIA 查询文档](https://docs.nvidia.com/deploy/nvidia-smi/) 保留无可用值，不能从包名、节名或安装版本反推当前加载的固件。Windows 显示驱动、包内固件与下文 Linux 参考源码使用各自的版本号，数值不同不足以诊断安装异常。未验证固件签名或执行其内容。

两个 GSP 文件直接按 ASCII 忽略大小写统计 8 个公开术语。GA10x 全为零，TU10x 仅 `floorsweep` 命中一次。单个词无法定位函数，零命中也不能排除某项功能。当前没有证据指明 AD102 的熔丝重新感知、影子层、OPT 屏蔽或复位发生在固件的哪段代码。

## 公开源码能确定的边界

参考 [NVIDIA Linux 620.85.02 源码](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/README.md#L1-L23)，提交 `f6913565e860631c94879f463d0f3e0a7e7da9e2`。[7 个文件的 Git 对象标识与链接](../references/gsp-sources.json) 已按标签和提交分别核对。按 `620.73.02` 查询该仓库 README 时 GitHub 返回 404，本报告没有将 Linux 实现当成本机 Windows 621.24 的同版实现。

1. **GSP 参与有前提。** [kernel_gsp.c 6623–6644](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c#L6623-L6644) 中 `kgspInitRm_IMPL` 对非 GSP 客户端直接返回，GSP 客户端才检查固件。可见 [启动与后续 RPC](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c#L6821-L6887)、[固件包版本检查](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c#L7592-L7647) 和 [后续设备信息处理](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gpu.c#L373-L382)。这些函数没有证明 GSP 在本机重写过拓扑。
2. **GR 获取已处理的结果。** [kernel_graphics.c 442–451](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gr/kernel_graphics.c#L442-L451) 在加载后请求静态信息。[内核实现](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gr/kernel_graphics.c#L1127-L1164) 会复用已初始化的数据。它经内部 RM 接口取得 [各 GR 的裁剪掩码](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gr/kernel_graphics.c#L1257-L1271) 与 [全局 SM 顺序](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gr/kernel_graphics.c#L1291-L1303)，分别复制到静态结构。这里只能定位结果的消费方，未定位固件内部如何计算每个 OPT 或 RECONF 位。
3. **直接再次查询可能命中缓存。** [非 MIG 的 GR0 会缓存静态拓扑](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gr/kernel_graphics.c#L1526-L1543)。[TPC 查询](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gr/kernel_graphics.c#L3617-L3638) 经 [管理器读取缓存](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gr/kernel_graphics_manager.c#L608-L628)。[清除此静态结构](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gr/kernel_graphics.c#L523-L559) 只说明软件缓存有生命周期。它不证明芯片里存在可改写的熔丝影子层，重复得到相同结果也不能证明物理熔丝又被采样过。

## 本项目的比对规则

- [ctrl2080internal.h 322–357](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080internal.h#L322-L357) 明确区分索引。非 MIG 的 `tpcMask` 按物理 GPC，MIG 按逻辑 GPC，`tpcCount` 始终按逻辑 GPC。不能拿两个数组的相同下标直接配对。记录采集接口、索引类型及采样时点。
- [公开接口中的 GPC、TPC 掩码](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080gr.h#L1420-L1459) 置位表示启用。截图的 STATUS 置位表示禁用。对比前须先限定有效位宽、过滤整组关闭和不可读值，再比较有效数量。此处没有调用这些内部控制接口。
- [全局 SM 顺序定义](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080gr.h#L1144-L1175) 使用裁剪后的逻辑编号。若截图确有六个活跃 GPC，其紧凑逻辑编号会是 0–5，不能据此将文字中的 5、6、7 直接转成截图中的 6、7、8。用独立 CUDA 计数交叉验证总量，待同一显卡、同一轮启动的物理拓扑日志确认位置。
- 本次对索引所列 7 份文本另做了 `resense`、`fuse_shadow`、`shadow_fuse`、`OPT_TPC` 和 `OPT_GPC` 字面检索，均未发现对应字面量。检索范围不覆盖完整驱动树或固件内部。若将来有同版公开固件说明或带采样时点的既有日志，应优先比对原始状态、RM 输出和 CUDA 枚举出现分歧的阶段。

## 复现与限制

在项目根目录运行 `python -B tools/gsp_inventory.py --save`（Windows，Python 3.11+）。工具限定 NVIDIA 驱动包和系统自带路径下的 nvidia-smi。每次在 references 新建 UTC 命名的 JSON，省略序列号、进程列表和固件内容。若 Windows 整份 XML 含无效字节，工具仅在完整 GPU 区块中匹配规定的 ASCII 字段。已检查截断 ELF、异常节表和非 ELF 文件的处理。未访问 MMIO、装载额外驱动、拆包执行或更改设备状态。
