# The same GR change points to two different STATUS slots

**Two published AD102 2689 comparisons have identical GR input and output vectors.** The count in dense row 2 rises from 5 to 6 in both. The STATUS change is at GPC8.TPC0 in one comparison and GPC6.TPC0 in the other. In each, the changed position already carried a RECONF marker. Neither shows a yellow OPT bit clearing.

| Evidence | STAT_GPC | Enabled STATUS slots | STATUS bit that clears | GR row gaining one |
|---|---|---|---|---|
| A · [earlier](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8154116116) and [later](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8155594357) | 0x03f | 6, 7, 8, 9, 10, 11 | 8.0 | 2 |
| C · [one paired report](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8189344115) | 0x90f | 4, 5, 6, 7, 9, 10 | 6.0 | 2 |
| [Local history](../experiments/gr-history.json) | 0x21f | 5, 6, 7, 8, 10, 11 | no paired measurement | unknown |

A and C here follow the [STATUS study](../experiments/status-transitions.json). [A](../references/community/extra-pair.json) combines separate reports matching on several device fields. Hardware identity and boot continuity remain unverified. [C](../references/community/c-paired.json) includes two versions of the same post-state observation. We compare the same diagnostic version first and use the later version as a consistency check. The two changed coordinates come from the reports' STATUS arrays. They do not identify local silicon.

## What stays equal

In all three baselines the complete six UNITS words are three copies of `0x00440005` followed by three of `0x00440006`. Both external post states switch only the third word to `0x00440006`. The GR topology word stays at `0x08040006`. All six identification words stay at `0, 0x101, 0x202, 0x303, 0x404, 0x505`. The reports describe all 12 GPC_RS_MAP entries as zero.

The [replay](../tools/gr_ids.py) also compares seven per-GPC arrays and three group masks within each external comparison. At the indicated bit, STATUS changes from 1 to 0 and OVR changes from 0 to 1. RECONF remains 1 and OPT remains 0. All other compared bits are unchanged. These data establish an ambiguity in the GR fields alone. Reading the mask alongside them distinguishes these layouts. For these two particular cases, taking the third enabled slot happens to work. [Other boards](gr-followup.md) contradict that procedure as a universal rule.

## Is MYINDEX/GPCID a physical label?

In [13 reports](../references/community/gr-ids.json) spanning AD102, AD103 and GA102, **all 96 printed words equal the zero-based dense row number multiplied by 0x101**. The set includes the [first two](gr-order.md) and [next five](gr-followup.md) external vectors, five external reports for A and C, and one local archive. There are 12 distinct topology fingerprints. These totals count reports and rows, not independent boards.

Interpreting either of the low two bytes directly as a STATUS slot fails in 55 rows. In 33 the number selects a disabled slot. In 22 others the selected slot has a different TPC count. For example, A's six dense numbers are 0 through 5, and all six slots are disabled by its mask. The printed arrows come from [enumerating the mask](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L9768-L9808). We tested the numbers independently of those arrows. We assign no hardware meaning to the byte boundaries. The two GA102 reports each mark five of 12 GPC_RS_MAP entries unreadable. Those entries remain unknown.

NVIDIA documents distinct index spaces even within [one data structure](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080internal.h#L322-L348). Outside MIG, the TPC mask uses physical GPC indices and the TPC count uses logical GPC indices. Their accessors check [chip capacity](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gr/kernel_graphics_manager.c#L603-L628) and [enabled population](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gr/kernel_graphics_manager.c#L1020-L1044) respectively. The [SM mapping implementation](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/nvidia/src/kernel/gpu/gr/kernel_graphics.c#L3215-L3222) copies the local logical TPC number. The [global ordering definition](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080gr.h#L1144-L1192) separately defines logical and virtual GPC labels. These sources do not identify the register word with a particular driver field.

## Exactly what a stable mapping would buy

Assume each GR row describes one enabled STATUS slot with the same active TPC count. Enumerating six-slot permutations gives the following results for **each** comparison.

| Model | Compatible assignments |
|---|---:|
| Before, three groups of each size | 3! × 3! = 36 |
| After, two smaller and four larger groups | 2! × 4! = 48 |
| Both observations, mapping allowed to change | 36 × 48 = 1,728 pairs |
| One identical mapping across observations | 2! × 3! = 12 |
| Changed row refers to the changed slot at neither observation | 24 × 36 = 864 pairs |

Under a stable mapping every surviving assignment places the changed slot at row 2. Without that assumption, the changed row can miss the changed slot twice. For C, take dense rows 0 through 5 and assign slots as follows.

| State | Row 0 | Row 1 | Row 2 | Row 3 | Row 4 | Row 5 |
|---|---:|---:|---:|---:|---:|---:|
| Before | 6 | 5 | **4** | 7 | 9 | 10 |
| After | 4 | 5 | **7** | 6 | 9 | 10 |

These hypothetical assignments reproduce both count vectors. Slot 6 moves from row 0 to row 3 while row 2 changes from slot 4 to slot 7. The enumeration finds that missing the changed slot twice requires at least three reassigned rows. Exactly 72 pairs attain that minimum. These combinatorial counts give no probability for what the driver actually did. A same-device observation linking physical labels to dense rows independently of counts could distinguish these cases.

## Reproduction

```text
python -B tools/gr_ids.py --check
python -B -m unittest discover -s tests -p test_gr_ids.py
python -B tools/gr_ids.py --extract one-ssdiag-report.txt
```

The optional third command accepts one existing plain-text report in the supported layouts. It verifies the printed window offsets and row pairing, preserves missing map coverage and outputs only numeric topology data and comparisons. The [tests](../tests/test_gr_ids.py) include a synthetic positive control in which the two bytes actually do contain the enabled slots. No live device access is needed.

## 中文摘要

两组公开 2689 对照中，第 3 行的 GR 计数都从 5 变成 6，完整 UNITS 字、MYINDEX/GPCID 字和 GR 拓扑字在两组对照的对应阶段完全一致。逐位对照却显示变化分别位于 GPC8.TPC0 与 GPC6.TPC0，两处原来均有 RECONF 标记，黄色 OPT 位没有变化。13 份记录的 96 行编号都等于行号乘以 0x101。把任一低字节当成 STATUS 槽号，有 33 行指向整组禁用槽，另有 22 行计数冲突。

如果假定同卡前后映射保持不变，每组对照只剩 12 种对应方式，变化行均对应变化槽。允许重新编号后，即使变化行两次都没有指向变化槽，也有 864 种可行组合。该反例至少需要三行重新分配。本机历史记录只有前态，不能据此指定本机物理槽或认定开核。
