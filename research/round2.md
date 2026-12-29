# 从 66 到 68 SM，发生变化的是哪个 TPC？

**这张 AD102 上，实际运行 CUDA 的仍为 66 个 SM。两份可复核的社区 AD102 前后对照都只看到 RECONF 位置转为活动。没有发现黄色独立 OPT 恢复的实测证据。**

## 区分状态变化和分类变化

先读同一物理槽前后的 STATUS，最后再检查模型。这样即便将来出现 OPT 保持为 1 而 STATUS 变为 0 的反例，也能直接计入并单独报告模型异常。[比较器](../tools/paired_status.py)和[合成反例测试](../tests/test_paired_status.py)都可离线运行。

|记录|活动 TPC|事前有 OPT 的位置|事前只有 RECONF 的位置|
|---|---|---|---|
|[T · TU106](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/tu106-1f11-windows-tpc-1225/README.md#L22-L36)|15 → 18|GPC0、1、2 的 TPC0，OPT 与 STATUS 同时从 1 到 0|未报告此层|
|[A · AD102](../experiments/community-a.json)|33 → 34|GPC6、7 的 TPC0 始终关闭|GPC8.TPC0 的 STATUS 从 1 到 0，OVR 从 0 到 1|
|[C · AD102](../references/community/c-paired.json)|33 → 34|GPC4、5 的 TPC0 始终关闭|GPC6.TPC0 的 STATUS 从 1 到 0，OVR 从 0 到 1|

[逐位结果](../experiments/status-transitions.json)中 A 缺少保护层，C 有两个诊断版本的相同后态，计为一次。C 的 CUDA 属性随之从 66 变到 68，未看到同一份材料里有 68 个 SM 执行任务并通过 CPU 对照。对这两份 Ada 记录，四个黄色位置均无变化，只能描述这两次观察。不能据此计算专门针对 OPT 的操作成功率。

## 黄色位在更早的记录中已出现吗？

[四份公开 M 记录](provenance-review.md)按每个物理 GPC 的六位字段展开，两类字段共 576 对值全部一致。整组禁用贡献 288 对。活动组的 288 对中有八个 DISABLE 标记和四个 RECONFIG 标记，其余为零。**两种标记都出现在公开链数据的解码结果中。** 仅从来源层看，无法解释为何社区前后读回仅有后一类位置变化。这个结果削弱了“黄色标记全部由驱动临时生成”的解释。两侧数据共享映射，采集阶段和物理熔丝状态并未独立证实。[数值复算](../experiments/chain.json)

## 同一个数量对应不同位置

[历史 H 与图像 S](../experiments/crosscheck.md)的整组掩码分别是 0x21f 和 0x03f，独立 OPT 分别为 GPC5、6 和 GPC6、7，RECONF 分别为 GPC7 和 GPC8。所有独立位置都在 TPC0。H 的 GR 单元计数依次为 5、5、5、6、6、6。S 同样能得到这一组数字，因此没有独立证据把其中一组位置指认为本次实测的物理位置。

合并 [12 条前态材料](layouts.md)后得到七种组掩码、六种位置布局。把活动 GPC 按物理编号升序排列，前两组的 TPC0 是独立禁用，第三组的 TPC0 是重配置。有三种掩码的这三个位置并不连续。这个事后观察给出了可检验的预测。记录间有关联，升序也不能当作硬件的实际调度顺序。

## 同一块卡的实际计算

[两次跨接口观测](../experiments/consensus-v2.json)与[复测](../experiments/consensus-v2-repeat.json)均为 CUDA 和 Vulkan 各 66 SM，NVAPI 和 NVML 各 8448 核心。NVAPI 返回 33 个 Shader SubPipe。直接将 33 当成本卡 SM 数会少算一半。Direct3D 12 返回 8448 个总通道，仅作数值对照。NVML BAR1 为 16 GiB。系统 D3D12 查询 OPTIONS16 返回 80070057，应用本地运行库成功查询到 GPUUploadHeapSupported 为假。这些字段不足以单独重建固件设置。

[三种计算路径](../benchmarks/README.md)均观察到 66 个不同 SM ID。另有[短时间重复试验](../experiments/repeatability.json)，13 个不同种子、13 次独立启动，共 13,631,488 个标量和 3,407,872 个索引，错误均为零。39 个温度样本为 44–47°C。每轮约间隔十秒，持续热负载下的稳定性仍未知。

再合并两轮各五次的矩阵复测，得到 [23 次启动的 46 个输出摘要](../experiments/matrix-digests.json)。[独立 CPU 重算](../tools/replay_matrix.py)按 17 组不同输入以 int64 累加，比对每次留存的 CPU 与 GPU 两个 SHA-256，全部一致。包含重复输入时共 24,117,248 个标量，去重后为 17,825,792 个。以上摘要仅验证数值输出，SM 调度和索引正确性来自当时采集。

## 哪种新数据最有价值

[排序模型](order-model.md)对七种掩码建立共同的先后关系并做独立枚举。仍有 864 种顺序符合全部观察，GPC0 在所有样本中关闭。取得一份 GPC0 处于活动状态的完整前态将有助于区分模型。若能找到一组在活动组内原先带 OPT 标记、后续 STATUS 确实转为活动的物理位置，应将其与同板驱动、实际 SM 覆盖、计算和回退记录分别交叉核对。
