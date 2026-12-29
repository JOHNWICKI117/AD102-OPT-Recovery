# A second 33-TPC observation and what would move at 34

**An archived AD103 and our AD102 software measurement agree at all 33 positions** when each position is represented by a logical group and a local rank. The dies have different physical layouts. On its own this agreement cannot locate a disabled TPC.

**The planned full-pair test could not be scored.** The AD103 file prints only the first SM of each TPC, twice. We report a narrower comparison below. No physical change, additional compute capacity or performance increase was measured.

## What was known before scoring

[carter-0's independent report](https://github.com/carter-0/nvunlocker/blob/88d8c8f81332feb3db53f47f9a20c8fac0068509/research/notes/other-attempts.md#L17-L23) identifies a 66-SM AD103-275 RTX 4070 Ti SUPER. Its [order file](https://github.com/carter-0/nvunlocker/blob/88d8c8f81332feb3db53f47f9a20c8fac0068509/research/evidence/files/oct18/work/ad103-topology/remote/ad103-sm-order.txt#L1-L68) and [archived mask window](https://github.com/carter-0/nvunlocker/blob/88d8c8f81332feb3db53f47f9a20c8fac0068509/research/evidence/files/oct18/work/ad103-topology/remote/fuse-820000-824000.bin) are in one project directory. The [separate inventory](https://github.com/carter-0/nvunlocker/blob/88d8c8f81332feb3db53f47f9a20c8fac0068509/research/evidence/files/oct18/work/ad103-topology/post-reboot-check.txt#L1-L7) also reports 66 SMs and group status 0xf88. The files lack a shared capture identifier. Comparisons using both assume the inventory belongs to the same layout and do not establish simultaneity.

Before comparing individual coordinates, we knew the reported totals, a histogram of the 66 printed entries, the physical masks and the source revision. We fixed [these predictions](../experiments/ad103-forecast.json) in a local commit using the [previously published models](https://github.com/JOHNWICKI117/AD102-OPT-Recovery/tree/49a49e0bb5042a14f9b6b86e142dee6ddd3deb16). This was a retrospective analysis of public files. There was no public preregistration.

The forecast's `sm_rows=66` counts printed entries, and `tpc_pairs=33` was the expected pair count. Treating the 66 entries as unique SMs was wrong. The two sections each contain SM IDs 0, 2, …, 64. The [source of the printout](https://github.com/carter-0/nvunlocker/blob/88d8c8f81332feb3db53f47f9a20c8fac0068509/research/evidence/files/oct18/work/ad103-topology/ad103-discovery-probe-580.95.05.patch#L50-L71) selects only local SM 0 from the [580.95.05 table](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/580.95.05/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080internal.h#L224-L242). The two sections agree in every selected field. We count one observation per global TPC and leave all odd SM IDs untested.

## Three different physical layouts

| Observation | Active physical slots | Isolated OPT positions | RECONF position |
|---|---|---|---|
| AD103 archive | 0, 1, 2, 4, 5, 6 | 0.0 and 1.0 | 2.0 |
| [AD102 local history H](../experiments/local-history.json) | 5, 6, 7, 8, 10, 11 | 5.0 and 6.0 | 7.0 |
| [AD102 screenshot S](../experiments/screenshot.json) | 6, 7, 8, 9, 10, 11 | 6.0 and 7.0 | 8.0 |

Here 2.0 means GPC2.TPC0. H and S are separate observations. Neither is a simultaneous physical readout of the local CUDA run. The masks on all three layouts reduce to the same set of six active rows, including three short rows. The six rows have 36 possible count-preserving assignments to logical groups. The positions in a short row have the same active mask regardless of the reason for the cut.

For AD103, [the source inventory definitions](https://github.com/carter-0/nvunlocker/blob/88d8c8f81332feb3db53f47f9a20c8fac0068509/research/evidence/files/oct18/work/ad103-topology/read_ad103_topology.py#L35-L57) locate group STATUS and the per-group STATUS, OPT, CTRL and OVR fields. We apply the previously pinned diagnostic's [AD103 widths](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L8568-L8579) and [Ada field layout](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L8654-L8702) to the archived bytes. This is a source-based decoding assumption. It gives zero for all seven selected CTRL, OVR, DEFECTIVE and DISABLE_CP entries. No assertion about physical integrity follows.

Two details matter for interpretation.

* The only whole group disabled among the seven actual slots is GPC3. Its width is four. Raw STATUS 0x3f and OPT 0x0f agree on those four bits. Counting the upper two bits as physical cuts would overstate the loss. There are 40 positions, four in that disabled row and three isolated gaps, leaving 33.
* GPC2 has STATUS 1, OPT 0 and a decoded RECONF value of 1. On the valid bits of all seven groups the union of OPT with the part of RECONF outside OVR reproduces STATUS. The two isolated OPT positions are distinct from this case.

## Representative-only result

Let q be the global TPC ID, g the logical GPC, k the local TPC ID and v the virtual TPC ID. The comparison uses one representative at each q in ascending order, with no relabeling or rotation.

| Check | Result |
|---|---|
| Reported SM index | 2q for all 33 representatives |
| Group | (q + 3) modulo 6 at all 33 positions |
| Local k within each five-member group | 1, 3, 0, 2, 4 |
| Local k within each six-member group | 0, 2, 4, 1, 3, 5 |
| v by (g, k) | 33 of 33 match the predicted natural PES ranks |
| [Local AD102 proxy](../tools/tpc_rank_check.py) by q | 33 of 33 match (g, k) |

The local proxy sorts the measured CUPTI labels within each affinity group and indexes the pairs by the smaller SM ID divided by two. The external table supplies actual logical indices. Their equality is a cross-check between methods on different cards. It cannot independently establish that an affinity label identifies a particular physical GPC.

Rotate, longest, first-maximum SCG and virtual SCG all predict the observed coordinates on this layout. Last-maximum SCG misses 33 of 33 coordinates, including 24 group mismatches. This 33-TPC case cannot decide the [38-TPC AD103 test](scg-order.md#prospective-test-on-two-ad103-profiles). The evidence does not increase the earlier count of 172 fully checked pairs.

## Where would one additional TPC appear?

**Prediction for the two existing AD102 comparisons A and C.** Their [measured STATUS and GR counts](gr-ids.md) change from 33 to 34 TPCs. A clears bit 0 at slot 8 and C at slot 6. No new global SM-order measurement is available for either change. The following results are conditional on the model, including the ascending physical-bit rank within a group.

All four models that matched the AD103 representatives agree on both count profiles. Before the change the first six group labels are 3, 4, 5, 0, 1, 2. Afterward they are 2, 3, 4, 5, 0, 1. Both sequences cycle with period six up to their respective totals. After the change there are four full groups. Each contributes bit 0 on its first turn.

**The model places the newly active bit at q = 0, 1, 2 or 3.** Under those assumptions, assigning it to q = 33 would be wrong. Only the shape of the order is predicted. The test cannot choose which physical slot changed or whether it was marked OPT or RECONF.

| Logical-to-physical mappings allowed | Result per comparison |
|---|---|
| All 36 before × 48 after | 1,728 combinations. Each possible new q occurs 432 times. |
| Only the 12 combinations retaining every group assignment | The added position is q = 0. Every surviving TPC moves from q to q + 1. |

These counts are combinatorial, without probabilities. Even allowing remapping, at least five old TPCs move. The growing group's old first turn had an offset of 3, 4 or 5. Its new first turn has offset 0 through 3. Inserting bit 0 pushes the five earlier members back by one six-position round. Each therefore shifts by the same positive amount, six plus the new offset minus the old offset. The range is 1 through 6. An [independent arithmetic test](../tests/test_ad103_order.py) checks this against the enumerated assignments.

An independent post-change table with a different group sequence would contradict the ordering prediction. Testing which **physical** TPC moved also requires an independent logical-to-physical map on each side. Neither core count nor q alone supplies that map.

## Reproduction and scope

```text
python -B tools/ad103_order.py --check
python -B tools/pair_shift.py --check
python -B -m unittest discover -s tests -p test_ad103_order.py
python -B tools/ad103_order.py --verify-files DIRECTORY
```

The first command compares the predictions against a stored digest of the deduplicated source projection. We encode (SM index, g, k, q, v) as five unsigned bytes per row in original order. The [second command](../tools/pair_shift.py) enumerates both comparisons. The optional final command takes the two original files in one directory under their existing names. It verifies their SHA-256 values and checks both sections, the numerical projection and the archived layers. [The reader](../tools/ad103_order.py) uses offline files only.

The [source repository's licensing note](https://github.com/carter-0/nvunlocker/blob/88d8c8f81332feb3db53f47f9a20c8fac0068509/README.md#L116) leaves redistribution terms unspecified. This repository contains the independent analysis, predictions, derived numerical facts and hashes. The archive, logs and third-party code stay at their source.

## 中文摘要

独立 AD103 记录的 33 个 TPC 代表项与本机 AD102 的软件分组及组内排名逐项吻合。源文件两次打印的都是偶数 SM，不能算作 66 个独立 SM 的验证。三份布局都显示两处独立 OPT 和一处 RECONF，但物理位置不同，软件次序无法定位具体槽。

对已有两份 AD102 的 33→34 计数变化，四种模型都把新增的第 0 位排在全局 TPC 序号 0 到 3 之间。若逻辑组与物理槽的对应完全不变，新增项排在 0，原有 33 项全部后移一位。这是待验证的预测。没有新增实机开核或黄色 OPT 恢复证据。
