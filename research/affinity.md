# Reading six affinity labels on one AD102

**中文摘要**　在一张 `10de:2689` 的 AD102 上，三次用户态 CUDA 采样直接读到六个 `SR_AFFINITY` 值 0–5。每个虚拟 SM 在三轮中始终对应同一个值。分组成员与此前 24 次时钟测量一致，两套 CUPTI 记录中的 33 个逻辑 TPC 均未跨组。两次对照逐线程读回正确的 lane 编号。历史记录的 `0x21f` 和截图的 `0x03f` 属于不同的整组掩码，本次没有同步读取物理拓扑。六个值不能直接定位物理 GPC 或黄色 OFF 单元，也没有观察到 SM 数增加。

The [observation record](../experiments/affinity.json) adds **numeric labels** to the previously observed [clock groups](clock-groups.md). Each of 66 virtual SM IDs returned one stable affinity value over three launches. Sorting by that value placed the logical TPC labels in order from 0 through 32 across both CUDA green context suites. All five launches ran on one system with driver 621.24. Temperatures at the two measurement endpoints were 41.92 and 41.97 °C.

## What was read

The [H20 work on page 6 of arXiv 2611.13860](https://arxiv.org/pdf/2611.13860#page=6) motivates testing for equivalence classes of SMs. The [cicuvc SASS decoder table](https://github.com/cicuvc/nvidia-sass-document/blob/cc57225ed4a737c2e68274dbadd7cb769ae8acad/tools/decode_s2r_s2ur.py#L15-L32) and [tmc special register table](https://github.com/tmc/lib/blob/84d7dc5f22f310a459a3add324b3d2c2aa97cb02/nvidia/x/obs/cudas2r/sr.go#L45-L76) provide third-party naming references. The evidence for this SM89 instruction comes from the local NVIDIA disassembly and the resulting observations.

The [kernel builder](../tools/affinity_kernel.py) compares disassemblies of two versions of its own measurement kernel. NVIDIA `nvdisasm` [13.5.37](../tools/cuda_offline.py) identifies one change in the instruction listing, from `SR_LANEID` to `SR_AFFINITY` as the source of the `S2R` instruction at kernel offset `0x50`. The two adjacent reads at `0x40` and `0x60` decode as `SR_VIRTUALSMID`. The name identifies how the decoder interprets the instruction. Its mapping to silicon remains an empirical question.

## Five launches

The [collector](../tools/collect_affinity.py) ran one warp of 32 threads per block. Each thread returned four little-endian unsigned 32-bit words holding its linear index, first virtual SM ID, measured value and second virtual SM ID.

| Sequence | Source | Blocks | Thread rows | Blocks per SM |
|---|---|---:|---:|---:|
| 0 | Lane control | 2,048 | 65,536 | 25–36 |
| 1 | Affinity | 2,048 | 65,536 | 25–36 |
| 2 | Affinity | 4,096 | 131,072 | 53–73 |
| 3 | Affinity | 3,072 | 98,304 | 38–54 |
| 4 | Lane control | 4,096 | 131,072 | 52–74 |

The offline audit parsed all 491,520 rows and verified each file digest. Every index matched its position, both SM readings agreed in every row, and each warp occupied a single observed SM ID. Both controls returned `index % 32` for all 196,608 rows. All 294,912 affinity rows agreed within each warp and across all blocks assigned to the same SM.

The same block index often produced a different reading across launches. Among shared block indices, the affinity changed at 926 of 2,048 positions for launches 1 and 2, 917 of 2,048 for 1 and 3, and 1,826 of 3,072 for 2 and 3. For example, block 879 ran on SM 9 with value 1 in launch 1 and SM 58 with value 2 in launch 2. A fixed lookup by block index alone cannot reproduce these outputs.

## Comparing the partitions

The clock group index below comes from sorting groups by their smallest SM ID. Each row matches an entire group across the 24 timing launches. The logical ranges were checked against [suite one](../experiments/green-map.json) and [suite two](../experiments/green-repeat.json). All 33 logical TPC pairs had a common affinity within the pair in each suite.

| Observed affinity | SM count | Clock group index | CUPTI logical TPC IDs | Blocks in runs 1 / 2 / 3 |
|---:|---:|---:|---|---|
| 0 | 10 | 3 | 0–4 | 337 / 671 / 503 |
| 1 | 10 | 4 | 5–9 | 336 / 667 / 504 |
| 2 | 10 | 5 | 10–14 | 330 / 664 / 497 |
| 3 | 12 | 0 | 15–20 | 347 / 696 / 520 |
| 4 | 12 | 1 | 21–26 | 346 / 694 / 520 |
| 5 | 12 | 2 | 27–32 | 352 / 704 / 528 |

For virtual SM ID `s`, the empirical formula is **`(s // 2 + 3) % 6`**. Testing `(s // 2 + a) % m` over `1 ≤ m ≤ 33` and `0 ≤ a < m` gives 561 possibilities. Only `m = 6, a = 3` matches all 66 labels. The unshifted formula gives the same membership sets. It misses all 66 numeric values. This distinction explains how the [earlier order model](logical-order.md) and clock grouping relate to the new reading. The search describes this sample and this family of formulas.

## Physical interpretation remains open

[Historical text and a separately supplied screenshot](../experiments/crosscheck.md) have different group-disable masks. Under the [12-slot interpretation](layouts.md), `0x21f` leaves slots 5, 6, 7, 8, 10 and 11 active, while `0x03f` leaves 6 through 11 active. Neither set equals the six values read here. Both layouts allow the same ordered counts of 5, 5, 5, 6, 6 and 6 TPCs. The historical sources lack a synchronized, independently established physical binding to these launches.

The evidence supports a logical partition consistent with six active GPCs. It cannot identify the physical slot behind an affinity label, locate an inactive TPC, establish that numbering survives reinitialization or demonstrate recovery. Those claims require additional evidence, including synchronized topology observations, an independent physical mapping and blind replication across layouts. The number of observed SMs remained 66 throughout.

## Single-process confirmation across all 33 TPCs

The [follow-up capture](../experiments/affinity-bound.json) removed a potential ambiguity in matching SM labels across processes. We created 33 short-lived green contexts. In each context, an FP32 probe and the same reviewed affinity kernel ran consecutively on one stream. We joined both observations to the CUPTI allocation by context ID. Each allocation had a single logical TPC bit. The mixed workload used 33 allocation records with no drops, 270,336 affinity readings and 401,408 FP32 thread results including two whole-device controls. All 33 triples of logical TPC, SM pair and affinity matched the previous measurements. The allocation activities alone carry no execution timestamps.

The [standalone replay](../tools/replay_bound.py) first derives the table without any historical lookup, then optionally compares it with the earlier captures. The saved per-block SM stream comes from the 32-lane validation in [the measurement code](../tools/bound_probe.hpp). The individual lanes for this follow-up are summarized at collection. Physical slots remain unresolved.

同一次进程内，在每个分区的同一条 CUDA 流上先测 FP32，再读亲和性。33 个分区独立关联 CUPTI 分配记录后，逻辑 TPC、SM 对、亲和性值三者全部与前一次对照吻合。当前只能定位活动组。

## Offline verification

```sh
python -B tools/replay_affinity.py --check
python -B tools/replay_bound.py --compare
```

The [standard-library replay](../tools/replay_affinity.py) reconstructs all 7,864,320 output bytes from the block-to-SM streams, per-SM values and control rule. It checks five SHA-256 digests and repeats the clock and CUPTI comparisons. A separate local comparison matched every reconstructed byte against the original buffers. Digests verify consistency with those records. They cannot independently authenticate the hardware.

### Optional Windows reproduction

This diagnostic is specific to the measured SM89 environment. It uses an architecture-specific instruction source outside the documented PTX register set. The tool verifies the generated code with [NVIDIA nvdisasm](https://docs.nvidia.com/cuda/cuda-binary-utilities/) and accepts only the two reviewed image hashes. No precompiled program is distributed. Follow the [Windows prerequisites](green-contexts.md#reproduction) and provide your own PCI address for BDF. Run each collection independently and compare its printed folder to the published observations. Review differences on a new board before drawing conclusions.

```text
python tools/cuda_offline.py --fetch
python tools/affinity_kernel.py
python tools/collect_affinity.py BDF
python tools/collect_green.py bound BDF
python tools/replay_bound.py --record BOUND_RUN_FOLDER --file my-bound.json
```
