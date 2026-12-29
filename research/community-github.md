# AD102 与 GA102 社区证据复核

截至 2026-12-29 16:11 UTC，按北京时间为 12 月 30 日 00:11。此次新增的 **2689 样本 C 有成对的 GPC/TPC 拓扑和 CUDA 属性记录**。它支持单个 RECONF 分类变化，两个独立 OPT 保持不变。在已核验材料中，尚未找到 Ada 黄色独立 OPT 恢复后同时具备拓扑、实际调度、计算正确性、长稳与可恢复证据的案例。

## 2689 的第三种布局

以下沿用[上一次报告](source-history.md)的 A、B 标识。三个来源均为 4070 Ti SUPER 的 AD102 版本。表内数字是从 0 开始的 GPC 编号，涉及的独立单元均为 TPC0。强度只评价所列观察。

| 报告及 UTC 日期 | 组掩码 | 独立 OPT | RECONF | 能确认的范围 |
|---|---|---|---|---|
| [A · 12-28](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8155594357) | 0x03f | 6、7 | 8 | 中。前态摘要与[后态日志](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue237-2689-gpc8-ovr-race-1228/AD102_post_unlock.txt#L627-L648)支持 33→34 TPC。作者注明正确性未测。 |
| [B · 12-29](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8184695903) | 0x21f | 5、6 | 7 | 弱。自述五轮覆盖 68 个 SM，2,621,440 项零错。未附成对日志和原始结果。 |
| [C · 12-29](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8189344115) | 0x90f | 4、5 | 6 | 强，限拓扑和属性。两个版本的后态矩阵一致，CUDA 属性从 66 增至 68。缺 SM ID 覆盖和 CPU 计算核验。 |

A 和 B 的板型与 VBIOS 相同。C 的 SUBSYS 为 `15007377`，VBIOS 为 `95.02.6c.00.8b`，驱动 582.99。板型、VBIOS、型号及 CUDA 总数都不能唯一定位单元，也无法确定社区投稿者与本机之间的关系。没有将这三份报告视作三张已证明独立的卡。

### C 的交叉核对

[脱敏字段与逐文件哈希](../references/community/c-paired.json)保留六份附件的原网址、SHA-256、行号和目标匹配结果。前后均按同一双卡系统中目标显卡的 PCI 总线地址对齐，不依赖 CUDA 排序。这里只读取公开的文本和 JSON，未执行任何附件。

| 阶段 | 读回记录 | GPC6.TPC0 | GR 合计 | 同卡 CUDA attribute 16 |
|---|---|---|---|---|
| 前态 | [0.9.12-ad102.1](https://github.com/user-attachments/files/36971529/preflight-20261229-214323-ssdiag-readonly.txt) | REC | 33 TPC | [66](https://github.com/user-attachments/files/36971537/preflight-20261229-214323-runtime-sm.txt) |
| 后态 | [0.9.12-ad102.1](https://github.com/user-attachments/files/36971536/postcheck-20261229-214345-ssdiag-readonly.txt) | ON | 34 TPC | [68](https://github.com/user-attachments/files/36971532/postcheck-20261229-214345-runtime-sm.txt) |
| 同一后态复核 | [0.9.13](https://github.com/user-attachments/files/36971528/postcheck-20261229-214345-ssdiag-0913-readonly.txt) | ON | 34 TPC | [68，JSON](https://github.com/user-attachments/files/36971535/runtime-sm-20261229-214348-result.json) |

三次读取的 7 个数组各有 12 槽。逐行按 [STATUS 模型](registers.md) 复算，36 个组记录均吻合。前后只有 GPC6 对应的 STATUS、OVR 两个字段变化，两个独立 OPT 位置和整组掩码不变。两份后态记录的七数组和三个组掩码完全一致。全组关闭 0、1、2、3、8、11，其中 13 个槽有保护标记。GPC0 的 DEFECTIVE 与 DISABLE_CP 分别为 63、40，说明这两列不能互相代替。该例补充了本机两份旧记录中没有覆盖的 OVR 非零状态，仍无法单靠观测鉴别物理熔丝和影子配置。

## RTX 3080 交叉样本

| 来源 | 型号 | 拓扑及反例 | 强度 |
|---|---|---|---|
| [#368 正文](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/368)、[跟进](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/368#issuecomment-8159640172) | 2206 FE，10 GB | GPC4 关闭，组内 TPC3 为 DEF。GPC0/1.TPC0 各为 OFF。跟进仍报 34 TPC、68 SM。 | 中 |
| [#169 评论](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/169#issuecomment-8184875548) | 2206，10 GB | GPC0 关闭，GPC1/2.TPC0 关闭。GPC6 的 RECONF 字超宽。 | 中 |
| [#404](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/404)、[诊断附件](https://github.com/user-attachments/files/36973015/ssdiag.txt) | 2206，10 GB | 12 月 29 日 15:32 UTC 新报告。GPC1 关闭，GPC0/2.TPC0 关闭。报告 34→34 TPC。实核后态为 68 SM。 | 中 |
| [#368 评论](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/368#issuecomment-8186629844) | 2216，10 GB LHR | GPC0 关闭，GPC1/2.TPC0 为 OPT，GR 总数 34。末槽超宽。 | 中 |
| [PR #375](https://github.com/physicsdolphin/nv-uefi-unlocker/pull/375)、[原始矩阵](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/fleet-tpc-tally/220a-full-redacted.txt#L602-L615)、[同型报告](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/368#issuecomment-8176097187) | 220a，12 GB | 机群第 14 卡 GPC1 全 DEF，GPC0.TPC0 为 OFF，35 TPC、70 SM。另一个投稿者报告相同布局。 | 强，限第 14 卡读数 |
| [#368 另一评论](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/368#issuecomment-8188290648) | Palit 12 GB，未明确 PCI ID | GPC5 整组 DEF，另有 GPC0.TPC1 为 DEF。按 STATUS 推算也是 35 TPC、70 SM。没有无保护的独立 OFF。 | 中 |

**诊断质量。** 三份 GA102 记录分别在 [2206](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/169#issuecomment-8184875548)、[2216](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/368#issuecomment-8186629844) 和 [Palit 12 GB](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/368#issuecomment-8188290648) 出现 `RECONF[6] = 0x00010301`。这个数超过每组 6 个 TPC 所容纳的范围。直接截取低位会凭空多出 TPC0 的 RECONF 归因。保留原始值并把该层该槽标为未知，其他可读层独立报告。#404 的附件为旧版 0.8.24，打印到 GPC7。GA102 应只用 GPC0–6，其 STATUS 为 `[1,63,1,0,0,0,0]`，与 34 个有效 TPC 一致。

**运行风险。** [机群汇总原文](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/fleet-tpc-tally/README.md#L6-L15)记录 3080 12 GB 在一次完整只读扫描启动同秒出现 Xid 62、154 和需要复位的提示。时间相关不足以证明扫描导致故障。机群的 35 张卡来自 25 台机器，只能用来比较布局，不能由此估计风险率或恢复率。

## 容易误判的其他证据

- [双卡 #346](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue346-dual-3080-2206-2216/README.md#L37-L50)有两张 3080 的 FP16、BF16 性能数据，缺少对应的系统内寄存器读回。吞吐变化不证明增加了 SM。[#169 的 3080 Ti](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/169#issuecomment-8184263852) 为 40/42 TPC，需与 3080 分开。
- [#390](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/390) 的 4070 Ti SUPER 为 2705、AD103。[#398](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/398) 的文字缺少充分可复核的板卡标识，暂不归入 2689。[#385 的 4090D](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/385) 摘要显示 9 个黄色 OFF、0 REC，缺前后验证。
- [4090 2684](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue237-2684-4090-ovr-gpc1-1228/README.md#L10-L13) 自述 130 个 SM 上逐 SM 检测 10 分钟零错，未附完整复算文件。[另一台 AD103 的三轮记录](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/ad103-2730-ovr-race-1229/README.md#L1-L20)出现过 TDR 和系统崩溃，第三轮观察 67 分钟未见驱动错误。单次短测成功不能证明长期稳定。
- [讨论 #358](https://github.com/physicsdolphin/nv-uefi-unlocker/discussions/358) 与 [8 张 4090 归档](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/8x4090-fuserows/README.md#L79-L80)都描述 128/144 SM 而组掩码不同的卡。按重叠来源处理，不视为两批独立证据。[#328](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/328) 与后续[映射核对](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8149686555)中的七份资料同理。

## 检索范围和限制

[来源索引](../references/community-github.json)列出检索条件、16 条重点报告、8 份仓库文件的 blob ID 和附件索引。GitHub 连接器按更新时间检索 2689、3080、AD102 TPC 和 12 月 28 日起更新的 issue，以及 12 月 20 日以来更新的 PR，返回数依次为 4、38、23、28、9，查询间有重叠。另取 #237、#368、#169 等九个 issue 的评论，重点核对目标型号。公开网页复查讨论、PR、issue 和[发布页](https://github.com/physicsdolphin/nv-uefi-unlocker/releases)。[当前预发布 rc6](https://github.com/physicsdolphin/nv-uefi-unlocker/releases/tag/v2.3.0-rc6) 中的 2689 高位样本与 A 重合。网页讨论回复可能未完整加载。没有覆盖所有外链、压缩包和图像，不作全网首例断言。

归档以 [3a2144d24e](https://github.com/physicsdolphin/nv-uefi-unlocker/tree/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence) 为准。去重单位是一条可关联的报告链。同一硬件的前后记录、评论引用、仓库归档和发行说明合为一个来源。证据强度“强”只表示所讨论字段有原始可复核资料，“中”表示片段或单侧记录，“弱”表示无配套数据的自述。没有一项强度评级代表开核认证。
