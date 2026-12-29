# 2689 样本 A 补证：早期独立诊断与实验内前态

**新增了一份更早的完整诊断。** 与实验内前态可以比较的五列共 60 个值全部相同。实验内前态仍缺 DEFECTIVE、DISABLE_CP 和三个组级掩码，不能从早期诊断回填。该记录补充既有样本 A，不增加卡数、独立实验数或新的物理布局。

## 三份资料的时序

同一公开账号在 2026-12-28 发布以下资料。全部时间均为 GitHub 评论创建时间，采用 UTC。附件具体采集时刻和是否同一次启动均未证实。评论相隔 52 分 20 秒，不能用作测试时长。

| 阶段 | 来源 | 可复核范围 |
|---|---|---|
| A0 · 较早独立诊断 | [14:50:41 的评论](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8154116116)，14:56:36 编辑。[公开附件](https://github.com/user-attachments/files/36933297/ssdiag_AD102.txt) | L614–620 的 GR 计数、L634–637 的七数组与组掩码、L641–654 的矩阵和汇总。 |
| A1 · 实验内前态 | [15:43:01 的后续评论](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8155594357)，[归档扫描 L5–16](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue237-2689-gpc8-ovr-race-1228/AD102_ovr_race.txt#L5-L16) | 12 槽的 OPT、RECONF、CTRL、OVR、STATUS。没有逐槽 DEF/CP 或完整组掩码。 |
| A2 · 后态诊断 | 同一条 15:43:01 评论的[完整后态附件](https://github.com/user-attachments/files/36934911/AD102_post_unlock.txt) | L608–614 的 GR 计数、L628–631 的七数组与组掩码、L635–648 的矩阵和汇总。附件 SHA-256 与[归档清单](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/issue237-2689-gpc8-ovr-race-1228/README.md#L38-L42)一致。 |

A0 与 A2 都标为 AD102、10de:2689、SUBSYS 41621458、VBIOS 95.02.6c.00.32、驱动 621.47、ssdiag 0.9.5。报告归属与板型特征相符，无法独立证明为同一物理设备，更不能认定为本机。

## 可复算的观察

- **A0 与 A1** 的共享字段逐项一致。仅在 A0 可直接核验组关闭掩码 0x03f、组缺陷掩码 0 和两条全零的 TPC 保护数组。这里的“仅”限于两个前态之间。
- **A1 与 A2** 的五列中，仅 GPC8.TPC0 对应的 STATUS 和 OVR 发生变化。GPC6.TPC0 与 GPC7.TPC0 仍为独立 OPT 关闭。不能据此主张实验期间保护位或组掩码保持不变。
- **A0 与 A2** 的完整字段对照中，DEFECTIVE 和 DISABLE_CP 均未见标记，组级掩码相同。两份日志中按顺序打印的六个 GR 单元计数从 `5 5 5 6 6 6` 变为 `5 5 6 6 6 6`，合计从 33 变为 34。工具按组掩码推导物理标签，不构成独立的物理编号证明。
- 66 和 68 是按每 TPC 两个 SM 推算的数量。这两份公开附件不能证明 CUDA 实际 SM 数、逐 SM 调度、计算正确性或长期稳定性。GPC0 在 A0 与 A2 都关闭，未获得 GPC0 活动的同 SKU 新反例。

[脱敏 JSON](../references/community/extra-pair.json) 中 `files[0]` 是 A0，`experiment_precheck` 是 A1，`files[1]` 是 A2。`changed_words` 只比较 A0 与 A2。原件链接与哈希用于核查，未保存完整诊断、账号、设备唯一标识或操作过程。
