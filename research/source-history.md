# AD102 的两种 66 SM 布局与上游 TPC 证据

2026-12-29，固定到 [physicsdolphin/nv-uefi-unlocker 的 main 快照](https://github.com/physicsdolphin/nv-uefi-unlocker/tree/3a2144d24ebd7118f0087cd62a22d58d1f9511b3) `3a2144d24ebd7118f0087cd62a22d58d1f9511b3`。本报告核对了提交历史、Rust 源码、上游测试断言、公开读数及讨论。未运行上游设备工具、模拟器或 EFI。所有外部数字都来自别人提交的材料或对其做的离线复算。当前主机测量以本项目的本次采集为准。

## 先确定是哪一张拓扑图

同一个 `10DE:2689`、SUBSYS `1458:4162`、VBIOS `95.02.6c.00.32` 存在两种公开记录。以下按物理槽编号，从 GPC0 开始。两条材料的证据完整度不同，不能据此推断投稿者与本机的关系。

|来源|GPC 禁用掩码|按置位推算的整行禁用|活动行内独立 OPT 位|RECONF 位|证据边界|
|---|---|---|---|---|---|
|[A，12 月 28 日的归档样本](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue237-2689-gpc8-ovr-race-1228/README.md#L8-L13)|`0x03f`|0–5|6.0、7.0|8.0|有操作前的五组字段、事后日志和 GPU-Z，驱动 621.47|
|[B，12 月 29 日的评论](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8184695903)|`0x21f`|0–4、9|5.0、6.0|7.0|作者自述 GPC_DISABLE 与 CUDA 核验，无全套前后矩阵附件|

A 的坐标与用户截图一致。B 的坐标与用户文字一致。B 的掩码是评论中自述的链上读数，尚无该板三种 GPC 掩码彼此相等的凭证。六个活动 GPC 各有六个 TPC，扣除三处单独屏蔽，两个布局都得到 33 TPC、66 SM。即使 CUDA 枚举了所有 66 个 SM，也无法凭数量选 A 或 B。尤其在 A 中，GPC5 整行关闭。直接把 B 的 5.0 移植到 A 会把整组和单项混为一谈。

**判别条件**　将同一次采集的设备标识、时间、`STAT_GPC`、`OPT_GPC_DISABLE` 和七组 12 槽向量绑定。先看第 5 与第 9 位，再逐行确认 active、OPT、RECONF 与保护位。若任一关键读数缺失、不可读、两个掩码冲突或呈第三种布局，保留未知或另建样本。不能凭社区、旧图、连续编号的 GR 单元或设备型号填空。[ssdiag 的活动 GPC 窗口](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L7913-L7917)按活动单元紧密排列，物理编号和窗口序号须分开记录。

### A 的原始日志离线复算

两份上游文本均按固定提交的 Git blob 和上游 SHA-256 核验。项目仅保留 [前态](../references/community/community-a-before.csv) 和 [后态](../references/community/community-a-after.csv) 的五组数字。从项目根目录运行 `python -B tools/check_community.py --check` 即可离线复算并比对 [结果与校验清单](../experiments/community-a.json)。[复算器](../tools/check_community.py) 还可用本地原文重新提取，字节截断或内容变化将导致拒绝导入。

取 [前态扫描第 5–16 行](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue237-2689-gpc8-ovr-race-1228/AD102_ovr_race.txt#L5-L16) 与 [后态第 628–631 行](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue237-2689-gpc8-ovr-race-1228/AD102_post_unlock.txt#L628-L631)，按相同物理槽依次比较 OPT、RECONF、CTRL、OVR、STATUS。每个时点各有 12 行，每行只计低 6 位。这里的前态指该次外部操作前的扫描，不能推定是一次独立的原厂冷启动。

|与前态比较|复算结果|
|---|---|
|60 个同名字段|仅 2 个差异。OVR[8] 从 0 到 1，STATUS[8] 从 1 到 0。OPT[6] 与 OPT[7] 仍为 1|
|逐槽比对 `STATUS = OPT \| CTRL \| (RECONF & ~OVR)`|前后各 12 个槽均相符。CTRL 全为零，无法由这个样本单独证明 CTRL 的作用|
|有效 TPC|33 → 34。后态 [GR_UNIT_TPC 合计 34](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue237-2689-gpc8-ovr-race-1228/AD102_post_unlock.txt#L614) 与 [矩阵](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue237-2689-gpc8-ovr-race-1228/AD102_post_unlock.txt#L641-L647) 对得上|

按每 TPC 两个 SM、每 Ada SM 128 个 FP32 通道换算，A 对应 8448 → 8704。它支持单一 RECONF 位变化，两个 OPT 位均未改变。上游还明确列出 [缺失的 CUDA 枚举、计算校验、热稳定和独立基线](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue237-2689-gpc8-ovr-race-1228/README.md#L182-L185)。B 自报 68 个 SM ID 和五轮正确性校验，无法补齐 A 的缺项。

## 普通 all-off 在哪一步停止

以下只讨论上游 host TPC 编辑阶段，不推断其他阶段是否执行过设备操作。

1. [配置解析](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/loader/src/cmp_fuse_core.rs#L2521-L2532) 把普通 `all-off` 解释为 `OffOnly`。[目标分类](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/loader/src/cmp_fuse_core.rs#L3848-L3869) 以 STATUS 中的关闭位为起点，排除 DEFECTIVE 或 DISABLE_CP 标记位、明确保留位及普通路径中整行禁用的 GPC。这不是对物理健康状况的测试。
2. [host 布局表](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/loader/src/cmp_fuse_core.rs#L2337-L2370) 覆盖五种 Turing、AD107 和 GA102。AD102 缺席，且该阶段 [数组上限为 7 组](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/loader/src/cmp_fuse_core.rs#L1968-L1974)。在 [execute_tpc_edit 入口](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/loader/src/cmp_fuse_core.rs#L3679-L3682)，AD102 无布局时会先返回 `Preflight`。同一源码的 [ssdiag 诊断布局](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L8566-L8579) 则有 AD102 的 12×6 图。旧 host 注释对高位保护字段的描述不能替代更新后的 [诊断映射测试](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L17772-L17803)。
3. 对已识别的 AD107，[Ada 条件](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/loader/src/cmp_fuse_core.rs#L3700-L3718) 拒绝自动模式、显式启用及整组请求，报 `UnlockUnsupported`。GA102 也拒绝自动模式和整组请求。对应 [AD107](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/sim/tests/cmp_fuse.rs#L3247-L3254) 和 [GA102](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/sim/tests/cmp_fuse.rs#L3602-L3609) 模拟测试都断言该阶段拒绝且写入列表为空。这些断言不代表在本机运行过。
4. [ssdiag 判读逻辑](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L8887-L8929) 将活动行中未受保护、具有有效 RECONF 且无 OPT/CTRL 重叠的关闭位标为 REC。黄色还可能来自整组关闭或保护映射不确定，故必须查看原始字段。[状态模型](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L12502-L12504) 中 OVR 只作用于 RECONF 项。某位只要 OPT 或 CTRL 为 1，该模型就预测 STATUS 保持 1。[上游对不可读、整组或保护重叠的处理](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L12545-L12604) 也将它们排除。
5. 在 AD102 上，[VERDICT](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L14229-L14256) 取决于 SS0/SS1 选择器是否匹配。它不能回答 TPC 数量、SM 是否可调度、计算是否正确或复位发生在什么阶段。

## Turing、Ampere、Ada 的证据能迁移到哪里

|样本|有记录的现象|可验证边界|
|---|---|---|
|Turing TU106，[RTX 2060 Mobile](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/tu106-1f11-windows-tpc-1225/README.md#L5-L18)|三个活动 GPC 的 OPT 与 STATUS 一同变化，15 → 18 TPC。驱动后读数保持，CUDA 自报 36 SM，观测 36 个不同 SM ID。报告还包含整数、FP32、FP16 和抽样 CPU 对照|表现随累加精度不同。FP16 输入、FP32 累加一项反而变慢。[仅存文字、退出恢复未测](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/tu106-1f11-windows-tpc-1225/README.md#L38-L43)，足以定义验收项，不能移植硬件结论|
|Turing TU102，[2080 Ti 系列](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/turing-tpc-unlock-matrix.md#L119-L126)|原始同为 34 TPC，社区样本按 2 OFF、1 OFF + 1 DEF、2 DEF 分别记录到 36、35、34 TPC|相同零售型号和原厂 SM 数不能预测单卡缺口。保护位清零也不能保证精度或寿命|
|Turing TU102，[T10 的整组反例](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/tu102-t10-gpc0-topology-1225/README.md#L27-L33)|一次状态已显示 28 → 33 TPC，但 GR 和 ring 仍报五组，Windows Code 43。另一次整组可见而内部零个活动 TPC 时报告死机|上游 [交接检查](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/loader/src/cmp_fuse_core.rs#L4289-L4318) 将枚举一致性和组内非空分开核实。该反例证明仅凭 STATUS 不充分，未证明 AD102 的初始化细节相同|
|Ampere GA102，[RTX 3080 FE](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/368#issuecomment-8159640172) 与 [3080 Ti FE](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/169#issuecomment-8168575759)|3080 维护者复核到重新感知被拒，SS 已变而计数保持 34 TPC。3080 Ti 的两处纯 OPT 位上 OVR 读数变动，STATUS 不动|这是两次独立的负结果。[上游说明](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/cmp-fuse-shadow.md#L1064-L1083) 仍将 GA102 列作实验分支，模拟通过不能覆盖后来的实机反例。不能据此预填用户的 3080|
|Ada AD107，[4060 Laptop](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/cmp-fuse-shadow.md#L1041-L1062)|归档记录感知控制未发生预期状态切换、影子内容未更新，控制层可追加屏蔽。其他板的独立 RECONF 结果可与此并存|这是对应芯片与实验条件的负结果，不能推断所有 AD102 的物理熔丝来源或可逆性|
|Ada AD102，本报告 A、B|共同指向单一 RECONF 得到变化，A 的原始字段仍保留两个 OPT 位|在所核对的材料中，没有两处独立 AD102 黄色 OPT 变为可调度且通过完整验收的证据|

将证据按层保存。芯片装载的配置、读出的 OPT 影子、驱动看到的 GR 拓扑、CUDA 真正调度到的 SM 是四种不同观测。OPT 与 STATUS 相同只能说明当前快照相符，无法独立反推出物理熔丝行、初始化顺序或是否存在另一层影子。B 对链读数的叙述仍缺可独立复核的原始数据。即使观察到保护位为零也继续保留正确性、温度和可恢复性门槛。

## 可立即采用的离线检验

- 把 A 的两段公开文本作为外部正负对照，在 12 槽中同时验证一处 REC 变化和两处 OPT 不变。若工具把变化记为 OPT 恢复、把 36 个整行 TPC 加入孤立 OFF 计数或填补缺失的前态 DEF/CP，则判解析失败。
- 用来自不同板的 GPC 掩码与单点索引故意混配。若把 A 的 0x03f 与 B 的 GPC5 单项合并，报告应标出坐标落入禁用行。若仅有 66 个 CUDA SM ID，应保持物理坐标未知。
- 复用 [#359 控制变量实验](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue359-1f11-dell-g7-tpc/README.md#L76-L90) 的分层思路。比较时保留驱动版本、SS 状态、BAR1、负载、时钟、功耗和热状态。若变了多项，不能把全部性能差异归因于多了一个 TPC。[该报告的 S3 故障和证据边界](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue359-1f11-dell-g7-tpc/README.md#L114-L131) 也说明短时计算通过不能代替生命周期验证。本阶段不触发电源状态转换。
- 排除错误的成功判据。[T10 负例](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/turing-tpc-unlock-matrix.md#L131-L133) 在 58 个 SM ID 均出现、INT32 通过的情况下，仍有 FP16 非有限值、FP32 大误差或驱动异常。任何一项出现就要保留为失败样本。

## 关键提交索引

下列短哈希均在本次获取的上游 Git 历史中核对，链接指向完整哈希。源码快照、发行标签和某台主机实际使用的二进制版本应分开标记。

|日期|提交|本报告用到的变化|
|---|---|---|
|12-25|[152d5d3](https://github.com/physicsdolphin/nv-uefi-unlocker/commit/152d5d3279c44d35f9b1861f0ffe607b6cfb3613)、[23df15f](https://github.com/physicsdolphin/nv-uefi-unlocker/commit/23df15f50b054b63515993e8753abb4c6f08a733)|Turing TPC 实现与整组拓扑检查分开演进|
|12-26|[905b3db](https://github.com/physicsdolphin/nv-uefi-unlocker/commit/905b3db1a32049405539d67a2ce6458b1a0d76fa)|TU106 现场报告和 Turing 样本矩阵|
|12-28|[00e366b](https://github.com/physicsdolphin/nv-uefi-unlocker/commit/00e366b476b922f44c258aa403e43b34f73d3b14)、[6263fb7](https://github.com/physicsdolphin/nv-uefi-unlocker/commit/6263fb79294350efe2340da17bb2f69bab9f4cbd)、[39d380b](https://github.com/physicsdolphin/nv-uefi-unlocker/commit/39d380b769fd9f7a8b881a0a73e4f934abed4add)|诊断拆分 OFF 与 RECONF，保护位和整组排除，高位槽映射更新|
|12-28|[be165cf](https://github.com/physicsdolphin/nv-uefi-unlocker/commit/be165cf6e0760cc8dbf67575f2532b7dd5a90bee)|归档 A 的原始结果|
|12-29|[db80bb2](https://github.com/physicsdolphin/nv-uefi-unlocker/commit/db80bb262c5892faa8f5ff4496030e8f445e640e)、[0d3b8a2](https://github.com/physicsdolphin/nv-uefi-unlocker/commit/0d3b8a26240a2528bbf90baca2dfb4c1a25d202c)|GA102 实验支持与 AD102 默认组件变化。两者都不构成黄色 OPT 可用证明|
