# A TPC ordering rule predicts 105 pairs on two other GPUs

**Follow-up.** [A GA106 record](ga106-counterexample.md) with a different gap contradicts both rules below. The original predictions and scores are preserved. The single missing-bit triple inferred below depends on an assumption that failed on the additional record.

**The precomputed sequence matched all 41 pairs in a public RTX 3090 table and all 64 pairs in an RTX 4090 table.** The rule uses enabled TPC positions and the order of logical groups. It also accounts for all 33 pair positions in our 66-SM AD102 experiment under a stated translation between two numbering systems. It does not identify which physical GPC on our board carries a particular mask.

The 3090 and 4090 results are checks against previously published data. We knew the mask and count profiles. We fixed the [rule](../tools/tpc_rank.py) and both [predicted sequences](../experiments/rank-predictions.json) locally before comparing the SM coordinates. A separate researcher had located the tables and reported their sizes. This was a retrospective test, without public preregistration. Both inputs come from one project and driver version. We made no rotation, relabeling or offset adjustment after comparison.

## Predicting a pair

1. For each logical group `g`, list enabled bit positions `p` from low to high. The position in this list is the local rank `k`, starting at zero.
2. Visit the even bit positions from low to high, then the odd positions from low to high. At each position visit logical groups in ascending order, skipping groups missing that bit.
3. The resulting sequence of `(g,k)` values predicts the rows in increasing global TPC order. In the five external tables each pair of adjacent SM rows has local SM IDs 0 and 1 and one global TPC ID equal to the row index divided by two, rounded down.

For a six-bit group with all positions enabled the local ranks appear as **0, 2, 4, 1, 3, 5**. With bit 0 missing, the visited bit positions are 2, 4, 1, 3, 5 and the local ranks become **1, 3, 0, 2, 4**. This distinction is observable within a group even when global totals agree.

## Results and controls

The last three columns count wrong pair positions. One control visits bits in ascending order without separating even and odd. The other compacts the masks to contiguous low bits first and then uses the same even-first rule. Both controls preserve every group count.

| Data | TPC counts by logical group | Pairs | Rule | Ascending bits | Compact first |
|---|---|---:|---:|---:|---:|
| [AD104 · RTX 4070](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/real_ad104/grfs_probe_real_ad104_4070.txt#L52-L98) | 5, 6, 6, 6 | 23 | 0 | 16 | 20 |
| [GA104 · RTX 3060 Ti](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/real_ga104/grfs_probe_real_ga104_3060ti.txt#L61-L99) | 3, 4, 4, 4, 4 | 19 | 0 | 10 | 15 |
| [TU116 · GTX 1660 SUPER](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/real_tu116/grfs_probe_real_tu116_1660s.txt#L38-L60) | 3, 4, 4 | 11 | 0 | 6 | 9 |
| [GA102 · RTX 3090](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/README.md#L166-L174) | one 5, six 6s | 41 | 0 | 28 | 35 |
| [AD102 · RTX 4090](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/README.md#L189-L199) | two 5s, nine 6s | 64 | 0 | 44 | 55 |
| [Local AD102 · RTX 4070 Ti SUPER](../experiments/affinity-bound.json) | three 5s, three 6s | 33 | 0 | 24 | 30 |

The first three records and the prior local measurements informed the model. The next two supplied the 105 prediction checks. The last row uses a different observation method. The numbers are correlated within a device, so 105 matches do not constitute 105 independent trials.

## A direct logical-to-chiplet link on three devices

The [580.159.04 interface](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/b81d58ee0224d1d290bef1c080592b619e184042/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080grmgr.h#L69-L105) takes a logical or local GPC number. In the legacy and device monitoring cases it returns a chiplet GPC ID. SMC clients have different semantics. The mask query in the same batch returns physical TPC bit positions. [Enabled bits](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/b81d58ee0224d1d290bef1c080592b619e184042/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080gr.h#L1466-L1505) have the opposite sense to a disabled-position STATUS mask.

| Source | Logical groups mapped to chiplet IDs | Active TPC masks, hex | Assignments using counts alone |
|---|---|---|---:|
| [AD104](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/real_ad104/grfs_probe_real_ad104_4070.txt#L211-L233) | 0, 2, 3, 4 | 3e, 3f, 3f, 3f | 6 |
| [GA104](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/real_ga104/grfs_probe_real_ga104_3060ti.txt#L214-L237) | 1, 2, 3, 4, 5 | e, f, f, f, f | 24 |
| [TU116](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/real_tu116/grfs_probe_real_tu116_1660s.txt#L173-L194) | 0, 1, 2 | e, f, f | 2 |

All 12 mappings agree across two batches. For each group the mapped ordinary mask equals the batch mask, its population matches the logical count, and the SM rows cover precisely those local ranks. For example, on AD104 the [index 1 row](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/real_ad104/grfs_probe_real_ad104_4070.txt#L119-L143) reports a zero mask but six logical TPCs. The map sends logical 1 to physical 2, which has all six bits set. This resolves the mismatch using a recorded association independent of the counts. These three maps also happen to be in increasing physical order. They cannot establish a general sorting policy.

The [extractor](../tools/grfs_extract.py) checks response bytes against the printed fields. A successful [batch](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/b81d58ee0224d1d290bef1c080592b619e184042/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080grmgr.h#L38-L55) can contain failed entries. The 72 unsuccessful out-of-range map and mask entries are excluded. The [separate AD104 physical-mask query](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/real_ad104/grfs_probe_real_ad104_4070.txt#L25-L26) failed and is recorded as null. In the [nine-field SM layout](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/b81d58ee0224d1d290bef1c080592b619e184042/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080gr.h#L1133-L1215), all 106 virtual GPC entries read zero. This column cannot separate groups in these observations.

## Two other tables and the local comparison

For the [GA102](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/ga102_boot1.bin) and [AD102](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/ad102_boot1.bin) records we used the [seven-field 575.51.03 SM structure](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/575.51.03/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080internal.h#L222-L243) and [separate masks and counts](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/575.51.03/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080internal.h#L282-L328). Both copies of each table matched byte for byte. Each record counts once. Logical counts assign the short masks to the first groups. Equal masks leave 720 and 725,760 count-compatible GPC assignments respectively. Neither record supplies a direct map here.

For our local data, group means observed affinity. Within each group, local rank means the rank of the CUPTI TPC bit in ascending order. We compared the sequence with the observed adjacent SM pairs ordered by their smaller SM ID. The external global TPC ID is **not** assumed equal to a local CUPTI bit. Our [previous local analysis](logical-order.md) found that 32 of 33 pairs disagreed with that identification.

For the three five-count groups we tried all 6³ possible choices of one missing bit per group. **Only (0, 0, 0) fits this model.** The next closest choice misses five pairs. Even the group sequence alone selects the same triple because the first observed group is 3. Groups 0 through 2 must all skip the first visited bit. This is a conditional inference. The [two historical layouts](gr-ids.md) place these groups at different physical slots and each permits 36 count-compatible assignments. Neither layout was collected simultaneously with the CUDA rows.

## What would distinguish explanations

All five external records share a limitation. Each short group lacks bit 0 and all others are full. A predictor that only knows group sizes and always puts the gap at bit 0 fits equally well. A record with a different missing bit or multiple missing positions in one group would distinguish those models. A difference in output would be evidence against a general rule. These data establish neither physical TPC identity for a particular local pair nor recovery of a disabled unit.

## Reproduction

```text
python -B tools/tpc_rank_check.py --check
python -B -m unittest discover -s tests -p test_tpc_rank.py
python -B tools/tpc_rank_check.py --verify-files DIRECTORY
```

The first two commands use the [three projections](../references/community/grfs-order.json) and [two test projections](../references/community/boot-order.json). The optional third accepts a directory containing all five original files under their original basenames. The [checker](../tools/tpc_rank_check.py) validates the pinned file identities and repeats the extraction locally. No original logs or binaries are bundled. The [tests](../tests/test_tpc_rank.py) independently enumerate the possible bit visitation orders and demonstrate the remaining counts-only ambiguity.

## 中文摘要

先固定排序规则和两组预测，再对比独立公开的 SM 表。RTX 3090 的 41 对和 RTX 4090 的 64 对都逐项吻合。规则先访问偶数位，再访问奇数位，遇到同一位就按逻辑 GPC 编号排列。三份较早的公开资料还提供了 12 组可交叉验证的逻辑到芯片 GPC 映射。

本机用亲和性和 CUPTI 组内排名作对照，33 对吻合。在这个模型下，三个短组各缺一位的 216 种组合中，只有三组都缺第 0 位符合观测。但目前每份外部资料的短组都缺第 0 位，仅按数量假定缺口也能解释结果。需要其他缺位模式来区分两种解释。本机仍无法区分两份历史布局，也没有黄色 OPT 恢复证据。
