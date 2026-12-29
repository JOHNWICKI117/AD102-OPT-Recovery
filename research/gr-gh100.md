# GH100 can report 66 TPCs with the largest groups at both ends

**Separate evidence.** [Two published SM groupings](hopper-order.md) test the software ordering assumptions. The measurements are from other sources and cannot be joined to the register observations here.

**A complete GR vector need not be in ascending order across architectures.** The second H100 and both H200 sections report 9, 8, 8, 8, 8, 8, 8, 9. All eight windows are readable. The active counts from STATUS sum to the same 66, with differences at positions 5 and 7. The [first H100](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/h100-gh100-2330/diag-unlock-0.9.7-2x.txt#L646-L677) supplies a control with matching positions.

This is a boundary on extrapolation from the [Ada and Ampere records](gr-followup.md). The [diagnostic chooses a separate indexing branch for Hopper](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L9492-L9508). Its name for that branch cannot establish how every GR row maps to a STATUS slot. These observations leave the AD102 ordering question open.

## What the public reports show

The upstream project already documents the two warnings on [H100](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/h100-gh100-2330/README.md#L51-L69) and [H200](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/h200-gh100-2335/README.md#L117-L129). We cross-checked both views of each GPU, enumerated shared assignments and added a regression test using the observed values. All indices start at zero.

| 0.9.7 section | Earlier slot table, lines | Active TPCs from STATUS | GR TPCs | Mismatches |
|---|---|---|---|---|
| [H100 1](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/h100-gh100-2330/diag-unlock-0.9.7-2x.txt#L646-L677) | 185–192 | 7 8 8 8 8 9 9 9 | 7 8 8 8 8 9 9 9 | none |
| [H100 2](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/h100-gh100-2330/diag-unlock-0.9.7-2x.txt#L1233-L1265) | 772–779 | 9 8 8 8 8 9 8 8 | 9 8 8 8 8 8 8 9 | 5, 7 |
| [H200 1](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/h200-gh100-2335/diag-unlock-0.9.7-2x.txt#L621-L653) | 160–167 | 9 8 8 8 8 9 8 8 | 9 8 8 8 8 8 8 9 | 5, 7 |
| [H200 2](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/h200-gh100-2335/diag-unlock-0.9.7-2x.txt#L1209-L1241) | 748–755 | 9 8 8 8 8 9 8 8 | 9 8 8 8 8 8 8 9 | 5, 7 |

The four sections reduce to **three distinct STATUS arrays and two distinct pairs of count vectors**. The H200 sections match. H100 2 has a different STATUS mask at slot 4, `0x80` versus `0x40`, leaving the same number of active TPCs. These are different GPU sections. None is a before-and-after observation.

* [NVIDIA's GH100 description](https://developer.nvidia.com/blog/nvidia-hopper-architecture-in-depth/) and the PTOP fields give eight groups of nine TPCs on the full die. Each report has STAT_GPC zero. Count all nine STATUS bits. In particular, `0x108` disables two positions in H100 1, leaving seven.
* The [0.9.7 stride correction](https://github.com/physicsdolphin/nv-uefi-unlocker/commit/ce85c1a3391aaa38b1ce1a36938a0f67925f7c12) predates these results. The extractor checks the printed 0x10000 spacing, matches early and late UNITS and STATUS words, and verifies the five low UNITS bits against the printed counts. The two views in one report are consistency checks, not independent measurements.
* MYINDEX/GPCID differs from `row × 0x101` by XOR `0x2000` on rows 2, 3, 4, 5 of H100 1 and 2, 3, 4, 7 of the other three. The low byte equals the row. The [earlier two-byte pattern](gr-ids.md) does not extend to these reports. The meaning of that extra bit is unknown.
* OPT, DEFECTIVE and DISABLE_CP read as `0xbadf5040`. RECONF has the same sentinel in seven positions and an out-of-width `0x10301` in the eighth. We exclude these from attribution. Nothing here supports a claim about OPT recovery.

## A swap fits, but other assignments work

Suppose each GR row corresponds to one STATUS slot, counts must match, and **the same permutation applies to all four sections**. The first count profile alone admits 4! × 3! = 144 assignments. The second admits 2! × 6! = 1,440. Across both profiles, a row and a slot must agree on a pair of counts.

| Counts in first and second profiles | GR rows | Possible STATUS slots |
|---|---|---|
| 7, 9 | 0 | 0 |
| 8, 8 | 1, 2, 3, 4 | 1, 2, 3, 4 |
| 9, 8 | 5, 6 | 6, 7 |
| 9, 9 | 7 | 5 |

There are 4! × 2! = **48 shared assignments**. Every one sends GR row 7 to STATUS slot 5. Row 5 may go to 6 or 7. Swapping 5 and 7 alone gives the unique solution moving the fewest rows. The cycle 5 → 6 → 7 → 5 also works. There is no evidence here that hardware minimizes moves or that all boards share a mapping. Applying a fixed swap to the diagnostic would exceed the evidence.

## Reproduce

```text
python -B tools/gr_gh100.py --check
python -B -m unittest discover -s tests -p test_gr_gh100.py
python -B tools/gr_gh100.py --verify-files H100-report.txt H200-report.txt
```

The first two commands use the [numeric records](../references/community/gr-gh100.json). The optional third checks both original files in the table, in that order, against their SHA-256 digests and re-extracts each section. The [tests](../tests/test_gr_gh100.py) check the [permutation enumeration](../tools/gr_gh100.py) independently using both count signatures and a subset recurrence.

The upstream [stride test](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L19929-L19990) builds both sets of counts from one array. The [additional test patch](../patches/ssdiag-gh100-pair.patch) supplies separate H200 arrays, preserves both positional warnings and checks all eight identification words. It adds one test and leaves production code unchanged. The [Rust harness](../tools/verify_gr_patch.py) also checks that the optional dense-order note stays off for this Hopper case. See [setup and results](../patches/gr-order-draft.md).

## 中文摘要

核对两份双卡报告后，四个设备段只有三种 STATUS 数组和两种计数组合。一个 H100 段与两个 H200 段均读全 8 组，合计 66 TPC，但 GR 首尾为 9，中间六个为 8，明确不按数量升序。若假设所有段共用固定映射，能同时满足计数的对应方案有 48 种。GR 第 7 行只能对应 STATUS 槽 5，第 5 行则可能对应 6 或 7。直接交换 5 和 7 只是一种假设。新增 Rust 测试保留两条原告警。该结果限制跨架构推断，不能外推为本机 Ada 的物理编号。
