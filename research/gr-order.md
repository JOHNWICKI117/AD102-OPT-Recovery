# What a 34th TPC would tell us

**A gain from 33 to 34 TPCs would leave the cause unresolved.** We tested six hypothetical one-slot changes against two archived AD102 layouts. If a runtime orders groups by increasing active count, each case produces exactly the same six counts. No gain was observed.

## Two field examples distinguish ordering models

The [AD103 report](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8163994795) and [GA102 report](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8168093897) include complete GR counts, STATUS arrays and warnings from ssdiag 0.9.12. We extracted [the numeric fields](../references/community/gr-order.json) and reproduced the warning positions in [the current pinned analysis function](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L10145-L10156). Both of these cards have all seven groups enabled. Removing whole-disabled rows cannot explain the discrepancy.

| Evidence | Counts in active STATUS order | GR unit order | Positional mismatches | Bijections consistent with counts |
|---|---|---|---|---:|
| AD103 | 5 6 6 3 6 6 6 | 3 5 6 6 6 6 6 | 0, 1, 3 | 120 |
| GA102 | 6 5 6 6 5 6 6 | 5 5 6 6 6 6 6 | 0, 4 | 240 |
| Local AD102 history H | 5 5 5 6 6 6 | 5 5 5 6 6 6 | none | 36 |

AD103 has a four-TPC slot at GPC3. The six-bit word `0x34` contributes one disabled bit within that width. The group mask `0xf80` has no set bit among slots 0–6. The GA102 rows each have six valid bits. For each die the replay extracts the low five bits of each UNITS word and checks the printed count. Within a count class of size k, k factorial different assignments have identical counts. Multiplying across classes gives the final column.

All three GR vectors agree with ascending counts. The first two disagree with the positional interpretation. [NVIDIA's open GR header](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080gr.h#L1144-L1192) describes increasing counts for virtual GPC IDs. This is a plausible explanation. It does not specify whether this GR window or SR_AFFINITY uses exactly that numbering, or how equal counts are ordered. A consistent count vector can still hide a genuine mismatch.

## Why it matters for yellow OFF

The [live affinity table](affinity.md) and the [historical GR vector](gr-evidence.md) both give 5, 5, 5, 6, 6, 6. The two historical inputs differ in physical coordinates. For each row below, assume one TPC becomes active at the stated slot while every other mask stays fixed. The letters denote archived layouts. Each pair of slots in column two represents two separate simulations.

| Class in that input | H / S slots at TPC0 | Counts in active slot order | Counts if sorted |
|---|---|---|---|
| OPT | 5 / 6 | 6 5 5 6 6 6 | 5 5 6 6 6 6 |
| OPT | 6 / 7 | 5 6 5 6 6 6 | 5 5 6 6 6 6 |
| RECONF | 7 / 8 | 5 5 6 6 6 6 | 5 5 6 6 6 6 |

Even a change confined to affinity label 2 would be ambiguous under this model. The two size classes after such a change would admit 2! × 4! = 48 count-preserving assignments. These are mathematical possibilities conditional on counts, without probabilities attached. Reordering an existing label cannot establish which STATUS bit changed. A useful paired measurement must retain the original physical slot masks on both sides, bind both captures to one adapter and verify actual execution and numerical results.

## Reproduce

Run `python -B tools/gr_order.py --check` for the [six scenarios and comparison](../experiments/gr-order.json). The [candidate diagnostic patch](../patches/ssdiag-gr-order.patch) keeps all existing warnings. It adds a note when complete active vectors in dense mode have equal counts after sorting and different positional order. See the [draft and Rust replay](../patches/gr-order-draft.md) and [the follow-up across three AD102 layouts](gr-followup.md).

## 中文结论

公开的 AD103 和 GA102 记录都没有整组禁用，直接按下标比较仍产生五条告警。两者按活动数量排序后都与 GR 一致。这支持检验虚拟编号顺序的假设，无法据此给每组指定物理编号。对本机两种历史布局各做三种单点模拟，若按数量升序，两处黄色 OPT 与一处 RECONF 的任一变化都会得到同一组计数。**即使以后观察到 68 个 SM，仅凭哪组从 5 变为 6 也不能证明黄色恢复。**
