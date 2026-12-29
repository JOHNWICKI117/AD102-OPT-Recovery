# 2689 活动组排序的独立样本核对

2026-12-29 16:30 UTC（北京时间 12 月 30 日 00:30）

**新增可纳入样本为 0。** 本轮没有得到新的支持证据，也没有找到合格反例。外部检验的分母为零，不能据此给出命中率，也不能把原有观察推广到所有 AD102。

## 事先确定的观察标准

将 `10de:2689` 上未被整组关闭的 GPC 按物理编号升序排列，检验第 1、2 个活动组的 TPC0 是否为独立 OPT，第 3 个是否为独立 RECONF。只比较原始基线。若独立、完整、通过一致性检查的同 SKU 样本显示不同组序、不同 TPC 编号或不同分类，就会反驳该固定排列。掩码未知、字段越界、数据不完整或状态已改变，都不能填入假定的排列。

入选需要同时核对 AD102 与 PCI ID、组级掩码、12 个物理槽及各槽 STATUS、OPT、CTRL、RECONF、OVR、DEFECTIVE、DISABLE_CP，或具有相同信息的原始表格。完整样本须能与既有记录区分。已有[样本 A、B、C](community-github.md)和 [#328 的旧样本汇总](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/328)不能充当独立检验集。

## 对候选资料的判断

| 候选 | 排除原因 |
|---|---|
| [Fedora 43 现场记录](https://github.com/nvdriver/nvdriver/blob/2b310448d9d79c011ae5971d832f20125b6e7591/docs/FIELD-REPORT-rtx-4070-ti-super-ad102-fedora.md#L1-L14)、[上游 #205](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/205)、[用户 PCI 枚举](https://github.com/JustAResearcher/gpu-unlock-ada/issues/3#issuecomment-6393991765) | 能确认 2689 身份。缺少逐槽的 TPC 层数据，无法判断排列。 |
| [12 月 29 日两卡供样意向](https://github.com/binulahi/ad102-fuse-map/issues/2#issuecomment-8190530774) | 仅表达后续提供资料意愿。没有公开列出两张卡的原始矩阵。 |
| [12 月 14 日附件说明](https://github.com/binulahi/ad102-fuse-map/issues/2#issuecomment-7711921869)、[已撤回的投稿](https://github.com/nvmmonkey/ad102-fuse-map/issues/1) | 前者正文没有所需数组，压缩附件未展开，独立性未知。后者正文已撤回。 |
| [另一项目的 #158](https://github.com/JustAResearcher/gpu-unlock-ada/issues/158)、[上游 #237](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237) | 公开数据说明存在同源风险。已分析案例的归档、后态和转述不重复累计。 |
| [#112](https://github.com/JustAResearcher/gpu-unlock-ada/issues/112)、[#390](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/390)、[4090D](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/385) | 前两例都是商品名相同的 AD103、2705。后一例为 AD102 的其他 SKU。均不检验 2689 的排序。 |
| [英文 VideoCardz](https://videocardz.com/newz/colorful-confirms-geforce-rtx-4070-ti-super-with-ad102-gpus)、[俄文 iXBT](https://www.ixbt.com/news/2024/06/25/rtx-4090-rtx-4070-ti-super-msi-ventus-3x-black.html)、[中文 IT之家](https://www.ithome.com/0/779/514.htm) | 只能核实不同厂商存在 AD102 板型。未见逐卡拓扑。另一个[中文报道](https://www.ithome.com/0/777/897.htm)引用同一英文消息。 |

## 检索边界

[可审计索引](../references/holdout.json)记录 19 条经筛选的线索或已知对照，并列出查询文本。网页检索分 8 组，覆盖中、英、俄语社区及公开硬件报告。GitHub 检索使用完整 PCI ID、AD102、STAT_GPC、TPC、GPC 等字段，另核对相关项目的公开 issue。数字 2689 会命中同号的无关 issue，未将其计作候选卡。

三页检索结果未能直接打开，单列为未核。未读取可能含敏感字段的原始存储区或压缩包，未执行第三方程序。检索工具可见范围有限，不能断言其他公开样本不存在。最值得后续复查的是 12 月 29 日的两卡征集线程，只有出现可归属到单卡的公开脱敏原态表，才重新评估纳入。
