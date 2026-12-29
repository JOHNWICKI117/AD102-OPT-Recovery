# AD102 活动 GPC 的排列与独立 TPC 位置

**可复核的共同点**　把每份前态记录中未整组关闭的物理 GPC 按编号从小到大排列，依次取相对序号 0–5。所查 7 种整组掩码均在序号 0、1 的 TPC0 出现单独的禁用标记，在序号 2 的 TPC0 出现重配置标记。由此可提出下一份同型记录的可检验预测。**相对序号是本分析自定顺序，不能当作驱动、固件或芯片内部编号。**

## 证据分层与去重

表中“物理三元组”依次列出两个独立禁用位置和一个重配置位置的 GPC，TPC 均为 0。H、S、C 使用七数组，M、N 仅作位置对照，缺失字段保持未知。每种组掩码只展示一次。

| 整组禁用 | 活动 GPC 升序 | 物理三元组 | 记录 |
|---|---|---|---|
| 0x21f | 5、6、7、8、10、11 | 5、6、7 | H |
| 0x03f | 6、7、8、9、10、11 | 6、7、8 | S、M1、N3、N4、N6 |
| 0x90f | 4、5、6、7、9、10 | 4、5、6 | C 前态 |
| 0x3c9 | 1、2、4、5、10、11 | 1、2、4 | M2 |
| 0x05f | 5、7、8、9、10、11 | 5、7、8 | M3、M4 |
| 0x81f | 5、6、7、8、9、10 | 5、6、7 | N5 |
| 0x837 | 3、6、7、8、9、10 | 3、6、7 | N7 |

- [H 与 S](../experiments/crosscheck.md) 分别来自本地历史文本和截图手工转录。S 仅在截图中可辨认 AD102，缺独立设备身份绑定。两者的覆盖范围及组掩码不同。社区 A 与 S、B 与 H 按位置重叠处理，均不另计数，不推断是否为同一张卡。
- [C](../references/community/c-paired.json) 的一次前态和同一次后态的两份读回按同卡处理。前后均保留序号 2 的原始 RECONF 标记，后态该处 OVR 也置位，STATUS 解除，CUDA 属性 66→68。后态活动组内仍有两处独立 OPT。统计只用其前态。
- M1–M4 直接取 [binulahi 的逐组 CSV](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/map/per_gpc.csv#L2-L49) 第 2–49 行，按[汇总表](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/map/per_die.csv#L2-L5)第 2–5 行对齐，省略唯一标识和贡献者。仅比较 `tpc_disable`、`tpc_reconfig` 位置并核对组掩码、保护位与总量。逐组 CSV 缺少 CTRL、OVR 和 STATUS，不能替代同阶段完整读数。
- N3–N7 依 [nvmmonkey 汇总表编号](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/results/summary.md#L9-L13)，结合[逐卡解码](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/results/decode.txt#L71-L249)和[位置汇总](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/docs/findings.md#L250-L257)。使用其报告的禁用与重配置分类，未复算底层寄存器。关联 [#328](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/328) 及转述不重复统计。两个公开表均使用固定提交，文件 Git 标识与行号详见[计算结果](../experiments/layouts.json)。
- [Reddit 讨论](https://www.reddit.com/r/nvidia/comments/1yvim31/experimental_256_cuda_core_unlock_for_the_rtx_4080/)中自述为工程样本的 2689 评论给出活动 GPC 5、6、8、9、10、11，两个 OFF 位于 5、6，RECONF 位于 8，均为 TPC0。与上述排列相容。此例只作叙述对照，评论所述另一张卡信息不足，均不计入表格。

因此共核对 12 条不同层次的记录，按整组掩码合并为 7 种，再按物理三元组合并为 6 种。记录数不能解释为独立板卡数。M2、M3/M4、N7 还反驳了“物理编号一定连续”的猜想。H 和 N5 的三元组相同而组掩码不同，可见即使已知三处物理坐标，也不总能反推其余活动组。

## 对 N 系列逐条核验 TPC 编号

原版比较器仅保留 N 系列的 GPC 编号，在结果中统一填入 TPC0。这会漏报非零 TPC 的反例。重新按汇总序号关联公开解码文件后，确认 15 条单独关闭记录均明确写有 TPC0。新版将每项记录为 `(GPC, TPC)` 二元组，转换相对序号时只替换 GPC 编号。下表逐行列出原始位置，在[计算结果](../experiments/layouts.json)的 `cut_lines` 中也保留了源行号。

| 公开解码原文 | DISABLE | RECONFIG |
|---|---|---|
| [N3 · 247–249 行](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/results/decode.txt#L247-L249) | (6, 0)、(7, 0) | (8, 0) |
| [N4 · 132–134 行](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/results/decode.txt#L132-L134) | (6, 0)、(7, 0) | (8, 0) |
| [N5 · 212–214 行](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/results/decode.txt#L212-L214) | (5, 0)、(6, 0) | (7, 0) |
| [N6 · 96–98 行](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/results/decode.txt#L96-L98) | (6, 0)、(7, 0) | (8, 0) |
| [N7 · 165–167 行](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/results/decode.txt#L165-L167) | (3, 0)、(6, 0) | (7, 0) |

旧版本和本次复算的汇总数字一致。新增反例分别把 N7 的三个位置之一改成 TPC5，程序保留非零编号并判为不符合模式。缺号、超出 0–5 的 TPC、重复坐标或整组已关闭的单独位置均拒绝计入。

## 哪些结论可以由计数推出

假设 12 个组恰好启用 6 个，且完全遵循这一排序模式。纯组合上，活动组集合有 C(12,6) = **924** 种。前三个物理编号中最大者记为 g，它之后还需留出 3 个编号，因此 g 在 2–8 之间。前三者共有 C(9,3) = **84** 个不同有序三元组，每个三元组可配 C(11−g,3) 个活动组集合。这个计数没有约束芯片具体布线、缺陷和产品筛选条件，不能解读为实物可能性的估计。

若只固定组掩码，再规定两处独立禁用和一处重配置各落在不同活动组的 TPC0，存在 C(6,2) × 4 = **60** 种类别位置组合。若每组内 TPC 编号也可自由选，则有 60 × 6³ = **12,960** 种。观察到其中一种排列后才归纳规则，样本也非随机，不计算显著性或恢复概率。

## 反证和复核

本范围内尚未观察到同型、同前态且可核实的相对位置反例。若新增样本的原始掩码显示其他位置，必须保留并重审假设。其他 SKU 不应混入分母，例如[同一资料中的第二张 4090](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/docs/findings.md#L250-L257) 有带缺陷标志的 TPC1，不能外推到全部 AD102。一个合成反例仅调换第三与第四个活动组的重配置标记，同时保持 33 TPC，程序能识别这种差异。

[比较器](../tools/compare_layouts.py)只用 Python 标准库与归档输入。[单元测试](../tests/test_layouts.py)枚举全部 4,096 个十二位掩码复核条件计数。项目根目录下的 `python -B tools/compare_layouts.py --check` 可核对结果，`python -B -m unittest discover -s tests -p test_layouts.py` 可复验八项测试。没有通过运行上述样本获得任何新的本机寄存器或 CUDA 数据。
