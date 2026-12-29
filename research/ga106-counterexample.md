# A missing middle TPC breaks both predictions

**Later tests.** Relaxing the local rank assumption admits [two fixed orders that recover all 172 pair coordinates](bit-orders.md). A [separate check of the PES and PPC fields](pes-index.md) finds a mismatch between the index conventions for counts and masks.

**Follow-up.** [The SCG comparison](scg-order.md) tests the scan order independently of the choice of PES members. It also gives a four-label test of inter-group ordering on AD103.

**The RTX 3060 record rejects the even-bit-first rule as a general explanation.** With the reported masks, it misses 6 of 14 pair positions. The alternative that infers a low-bit gap from group counts misses 4. The [earlier 105 matches](tpc-rank.md) still reproduce on the RTX 3090 and 4090, whose short groups all lack bit 0.

This changes what we can infer from our local AD102 ordering. Two new descriptions fit the available examples and both allow a missing bit **0 or 1** in each short group. Neither position is established by pair order alone. The historical STATUS arrays remain separate evidence. No change in OPT or working SM count is reported here.

## A comparison fixed before scoring

The [public GA106 record](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/README.md#L94-L132) contains two identical copies of each table. We count them once. The [source project's observation](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/crates/kf-abi/src/grfsinfo.rs#L80-L87) that the smallest group appears at a different physical and logical index motivated this comparison.

First we read only the masks and counts. The [five-position profile](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L8561) agrees with the two full masks. Physical slots 0, 1 and 2 have enabled masks `0x1f, 0x1b, 0x1f`. Logical counts are 4, 5, 5. By count alone, logical group 0 can only correspond to slot 1. This leaves two logical-to-slot assignments, [1,0,2] and [1,2,0]. Both give the same sequence of active masks.

We fixed [both predictions](../experiments/ga106-predictions.json) locally before reading the SM coordinates. Both use the [unchanged rule](../tools/tpc_rank.py). The measured-mask version omits bit 2 in the short group. The counts-only version omits bit 0. Each prediction is an ordered list of (logical GPC, local logical TPC) pairs. We scored the lists in global TPC order with no alignment changes. This is a retrospective comparison to published data, without public preregistration.

| Input | Incorrect global TPC indices | Exact positions |
|---|---|---:|
| Recorded mask 0x1b | 0, 1, 2, 5, 8, 11 | 8/14 |
| Low-gap assumption 0x1e | 2, 5, 8, 11 | 10/14 |

The two predictions differ only at indices 0, 1, 2 and 8. On those four, the counts-only prediction is correct twice. Both miss 2 and 8. **The counts-only prediction gets the group label right in all 14 positions, yet misses every local TPC in the short group.**

## Why changing the group order cannot fix the model

Suppose local TPC numbers are ranks in ascending order of enabled bit position. Suppose also that all groups visit bit positions in one common sequence, skipping gaps. Ignore how groups are interleaved, so every possible tie-breaking rule is allowed.

The two full groups each visit local ranks **0, 2, 4, 1, 3**. That forces the common bit sequence. Deleting bit 2 leaves 0, 4, 1, 3. Compress those positions against the ordered active set [0,1,3,4] and the predicted local ranks are **0, 3, 1, 2**. The actual short group visits **0, 2, 3, 1**. The [enumeration](../tools/pes_order.py) finds zero compatible common orders among all 120. The contradiction rules out the joint assumptions. It does not identify which assumption fails.

## What the additional fields suggest

These two candidate models were designed **after seeing the counterexample**. They are descriptions of an ordering, with no claim about the hardware scheduler.

The reported `tpcToPesMap` associates adjacent positions with a common PES label. For GA106 the first five entries are [0,0,1,1,2]. With bit 2 absent, the three queues of **local ranks** are [0,1], [2] and [3]. Taking one entry per nonempty queue per round produces 0, 2, 3, 1.

We tested two ways of choosing a queue order. Both keep that order across rounds and use the same convention to interleave the resulting group streams.

* **Rotate** starts with the first longest queue, then continues cyclically by index.
* **Longest first** processes queues in decreasing order of initial size, breaking ties by increasing index.

Both fit 172 pairs across the six external tables and the 33 local pairs under the [previous affinity and CUPTI interpretation](tpc-rank.md). The six external tables are the prior five plus this GA106 record. They are all fitting examples for these new models. For four records with a ninth SM field, numbering the local ranks by rounds in natural PES order also matches all 67 pair values of `virtualTpcId`. Its rank is checked by pair identity separately from the interleaving. The 575 tables lack that field. We use the grouping array, without assuming every ancillary PES field is populated.

The virtual-rank check is common to both descriptions. It has no power to choose between them.

### Why the apparent bit-0 answer is ambiguous

Under both descriptions, deleting either member of an adjacent pair leaves the same queue sizes and the same compressed ranks. The [tests](../tests/test_pes_order.py) check all 63 nonempty six-bit masks and their 26 possible nonempty queue-size patterns. Swapping a gap within a PES pair leaves the output unchanged.

| Data | Search | Surviving omissions in either fitted model |
|---|---:|---|
| GA106 order only | 5 | bit 2 or 3. The independently reported mask selects bit 2. |
| Local AD102 order only | 216 | all 8 triples choosing bit 0 or 1 separately in each short group |

The local comparison borrows the six-position grouping [0,0,1,1,2,2] from the public RTX 4090. We have no simultaneous local measurement of this grouping and the CUDA rows. The eight possibilities are conditional on the fitted models, with no probability attached. They do not replace the recorded [local STATUS observations](gr-ids.md).

## A prospective test on AD102

Two [existing 4090 reports](gr-followup.md) give different predictions for the two fitted models. Their missing positions are already known, but we lack a matching SM-order table for those same observations. The signatures below use **only the subsequences of local TPC IDs for each five-count group**, filtered in ascending global TPC order. They require no guess about the order of the other groups.

| 4090 record | Short active masks | Rotate | Longest first |
|---|---|---|---|
| [A](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8156510705) | 0x37 and 0x3b | 0 2 3 1 4 twice | 0 3 2 1 4 twice |
| [B](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/370#issuecomment-8174393917) | 0x3e and 0x3b | 1 3 0 2 4 and 0 2 3 1 4 | 1 3 0 2 4 and 0 3 2 1 4 |
| [C](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8159115112) | 0x3e twice | 1 3 0 2 4 twice | same |

For A, the second and third entries distinguish the models in either short group. The PES sizes are [2,1,2]. Rotation visits labels 0,1,2. Sorting by size visits 0,2,1. This assumes each STATUS slot contributes one group and that the six-position grouping applies. An observation matching neither signature would count against both. No outcome has been observed for this test.

## Reproduce and check provenance

The [numeric supplement](../references/community/pes-order.json) contains the new GA106 results and selected fields for the earlier five records. The [extractor](../tools/pes_trace.py) checks the original file hash and repeated tables. It reads the [580 internal format](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/b81d58ee0224d1d290bef1c080592b619e184042/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080internal.h#L224-L247), with 240 nine-field entries per engine, and the [matching masks](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/b81d58ee0224d1d290bef1c080592b619e184042/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080internal.h#L286-L332). The 28 used SM rows form 14 adjacent pairs. The [earlier formats](tpc-rank.md) are decoded separately.

```text
python -B tools/pes_order.py --check
python -B -m unittest discover -s tests -p test_pes_order.py
python -B tools/pes_order.py --verify-files DIRECTORY
```

Only the optional third command requires the six original files, with original basenames, in one directory. The [GA106 file](https://github.com/reindertpelsma/kayfabe/blob/921c39444faede8c36e69eef50f8aa5103328378/traces/rpctrace_ga106_boot1.bin) comes from the same published revision as the prior five files. No live GPU access is needed.

## 中文摘要

GA106 的短组缺第 2 位。先固定预测再核对表，原奇偶规则错了 6 对，只按数量假定缺首位的规则错了 4 对。后者虽然每次都找对了组，短组内四个 TPC 的顺序却全部错误。即使允许任意组间穿插，120 种共用位序也没有一种能在按活动位升序编号的前提下解释全表。

事后提出的两种 PES 分组模型能复现六份外部记录和本机的配对次序，但都无法区分同一个 PES 内的两个位置。本机从次序反推的候选因此由旧模型下的 1 种变为新模型下的 8 种。历史读回本身没有改变。两份已公开的 4090 布局可以区分这两个候选模型，尚缺对应的同卡 SM 表。没有新增开核证据。
