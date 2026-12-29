# 样本 C 的双卡配对 / Sample C device pairing

[样本 C / Original report](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8189344115) · [六份附件的 SHA-256 和行号 / Six attachment hashes and line ranges](../references/community/c-identity.json)

| 设备 / Device | 后态 / Post nvidia-smi | CUDA ordinal 前→后 / Before→after | CUDA 属性 16 / SM count |
|---|---:|---:|---:|
| RTX 4070 Ti SUPER | 1 | 0→0 | 66→68 |
| 另一设备 / Other device | 0 | 1→1 | 36→36 |

## 中文

[后态汇总](https://github.com/user-attachments/files/36971534/postcheck-20261229-214345.txt)第 149–151、166–168 行显示，两套工具对双卡的编号恰好相反。按型号与规范化的 PCI 总线地址配对，两张卡都能对应。[前态摘要](https://github.com/user-attachments/files/36971533/preflight-20261229-214323-gate.txt)第 7–8 行也记录了两个计数。缺少可跨次核验的唯一板卡标识，因此只能确认记录一致。

[前态 JSON](https://github.com/user-attachments/files/36971530/preflight-20261229-214327-result.json)和[后态 JSON](https://github.com/user-attachments/files/36971535/runtime-sm-20261229-214348-result.json)各 57 行，仅第 4、16、30 行不同。第 4 行的本地生成时间相隔 21 秒，第 16 和 30 行重复报告同一个目标计数。第 31、49 行显示两设备属性查询均成功。

[前态文本](https://github.com/user-attachments/files/36971537/preflight-20261229-214323-runtime-sm.txt)和[后态文本](https://github.com/user-attachments/files/36971532/postcheck-20261229-214345-runtime-sm.txt)第 1、3、7 行明确只查属性，未启动计算内核。原评论 Markdown 第 19 行也说明未做性能、逐 SM 正确性及温度长稳测试。两次查询无法证明 68 个 SM 实际接收了作业，也没有 CPU 参考结果。21 秒只反映记录间隔。

## English

The [post-check](https://github.com/user-attachments/files/36971534/postcheck-20261229-214345.txt) lists the two devices in opposite orders in lines 149–151 and 166–168. Matching model and normalized PCI bus address pairs both devices across the tools. The [initial summary](https://github.com/user-attachments/files/36971533/preflight-20261229-214323-gate.txt) corroborates both initial counts in lines 7–8. The records lack a unique board identifier for an independent identity check.

The [before](https://github.com/user-attachments/files/36971530/preflight-20261229-214327-result.json) and [after](https://github.com/user-attachments/files/36971535/runtime-sm-20261229-214348-result.json) JSON files each have 57 lines. Only lines 4, 16 and 30 differ. The local generation times on line 4 are 21 seconds apart. Lines 16 and 30 report the same target count twice. Lines 31 and 49 show successful attribute queries for both devices.

The [before](https://github.com/user-attachments/files/36971537/preflight-20261229-214323-runtime-sm.txt) and [after](https://github.com/user-attachments/files/36971532/postcheck-20261229-214345-runtime-sm.txt) text logs describe property queries without a kernel launch in lines 1, 3 and 7. The original comment also rules out performance, per-SM correctness, thermal and extended stress testing on raw Markdown line 19. These records provide no scheduled SM IDs or CPU reference results. The 21-second interval measures only the spacing between reports.
