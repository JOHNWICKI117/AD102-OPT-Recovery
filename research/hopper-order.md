# A group disappears at 32 and returns at 62 on two Hopper measurements

[Follow-up with a second H100 layout](skyline.md) tests whether a separate pass over the remaining TPCs explains this return.

**The H100 and H200 reports agree on the grouping of the first 128 SM identifiers, yet they have different group sizes.** Both contradict every tested extension of our earlier ordering rules. A small example is enough to check the result. The SM pairs (2, 3) and (92, 93) belong to the same group in both papers. Every candidate in our fixed sets separates them.

This limits what we can infer from a software grouping. The [AD102 predictions for 33 to 34 TPCs](ad103-order.md#where-would-one-additional-tpc-appear) remain conditional. We have no post-change ordering table for either AD102 comparison.

## What we compared

* [Liu, Chen and Carlson, DGNA, Table 4, page 16](https://arxiv.org/pdf/2607.19922#page=16) report H100 SM membership alongside the memory topology. We use the eight GPC groupings. Their discussion on page 15 describes thread block cluster measurements.
* [Fan et al., Figure 3a, page 5](https://arxiv.org/pdf/2609.24270#page=5) give one H200 layout. We use the H200 panel only. [Section 5.1](https://arxiv.org/pdf/2609.24270#page=4) distinguishes IDs 0–123 from 124–131. The authors use cluster placement for the first set and L2 bandwidth to assign the remaining SMs. Their figure's drawing order does not supply physical chiplet numbers.

Each source covers SM IDs 0 through 131 exactly once. In each, the two IDs 2q and 2q+1 belong to one group for every q from 0 through 65. Here **q indexes a pair of reported SM IDs**. It is a proxy for the global TPC index. The [PTX specification](https://docs.nvidia.com/cuda/archive/12.5.1/parallel-thread-execution/index.html#special-registers-smid) allows noncontiguous SM identifiers and changes after rescheduling. We have no same-device firmware tables, no linkage to the [separate GR reports](gr-gh100.md) and no mapping of MIG instance IDs to these measurements. These are full 132-ID comparisons only.

NVIDIA's [Hopper description](https://developer.nvidia.com/blog/nvidia-hopper-architecture-in-depth/) puts nine TPCs in each of eight GPCs on a full GH100, with two SMs per TPC. We test only which q positions share a group. The [numerical projection](../references/community/hopper-membership.json) labels groups in order of first appearance. This removes arbitrary names and preserves every same-group relationship.

## A forecast based only on counts

We knew the two group-size profiles from an initial survey. Before extracting the per-ID assignments for scoring, we committed [the forecast set digests and comparison rule](../experiments/hopper-forecast.json) locally. The papers were already public. This is a retrospective test without public preregistration.

| Source | Sorted pair counts | Distinct input orders | Same-group pairs of q positions |
|---|---|---:|---:|
| H100 | 8 8 8 8 8 8 9 9 | 28 | 240 |
| H200 | 6 8 8 8 9 9 9 9 | 280 | 243 |

The [earlier models](scg-order.md) include two fixed group priorities and a score recomputed after every selection. Rotate begins at the first longest group and proceeds cyclically. Longest visits groups in descending order of initial count. Both take one member per nonempty group per round. We allowed every input order in the table, without assuming that GR rows were sorted.

For the SCG score we assumed three represented PESs per group, then repeated the test with each constant count from one through six. These are sensitivity parameters. Within a group the best candidate always preserves a represented PES if possible, because the other two fields are identical for all candidates in that group. With r members left and p initially represented PESs, the remaining number represented is therefore min(r, p). This lets us test group order without specifying TPC bit positions or the within-group tie rule.

For each of the 2,145 unordered pairs of q positions we ask whether both members have the same label. Each error is one disagreement on this question. These relationships are correlated. The ranges below include all candidate input orders.

| Rule | H100 distinct outputs | H100 errors | H200 distinct outputs | H200 errors |
|---|---:|---:|---:|---:|
| Longest | 1 | 372 | 1 | 366 |
| Rotate | 7 | 370–372 | 140 | 328–368 |
| SCG, three PESs | 28 | 372–384 | 280 | 364–392 |
| SCG, union over one to six | 28 | 372–384 | 280 | 364–392 |

There are **127 pairs** where every candidate disagrees with its corresponding source for both chips. The example q=1 and q=46 is one of them. The same scoring code also checks that the six earlier full tables and the local AD102 proxy still satisfy the group selection rule for their assumed PES counts.

## A contradiction that survives all 4,096 possible tails

All three models must start in a largest group. For SCG the first score field measures the smallest fraction of starting capacity left across groups, scaled by 512 and truncated. At the first step a group of size nine leaves a score of 455. A group of eight leaves 448, and a group of six leaves 426. The first field dominates any PES effect or tie breaker.

The group containing q=0 has only eight members on H100 and six on H200. **Discard the final four assignments entirely** and it still cannot be largest. It already has four members among the first 62 positions. Two other groups already have nine each. Even assigning all four unknown members to the first group would bring it only to eight.

We checked all eight choices independently at each of four positions. None of the 4,096 completions can satisfy the first choice. Restricting the completions to the reported size profiles leaves just one way to complete the H100 prefix and 120 ways to complete the H200 prefix. On H200 two remaining assignments go to the first group, and two go to distinct groups among the five with eight members. There are ten such choices and twelve arrangements per choice.

## A separate check without a starting priority

This diagnostic was designed after seeing the results. Give the groups any fixed cyclic priority. For each proposed prefix, first appearances determine the only possible relative order of its groups. Count how many times each appeared in that prefix and replay one visit per nonempty group per round. Find the longest prefix that agrees exactly.

| Pair positions | Group labels in order of first appearance | Interpretation |
|---|---|---|
| 0–31 | 01234567 repeated four times | All groups participate |
| 32–59 | 1234567 repeated four times | Group 0 is absent |
| 60–61 | 67 | Two groups still participate |
| 62–65 on H100 | 0000 | Group 0 returns |
| 62–65 on H200 | 0015 | Group 0 returns, followed by 1 and 5 |

Both longest prefixes have **62 positions**. Group 0 last appeared at q=24. If it still had any entries, the next round would have started with it at q=32. Seeing it again at q=62 rules out even an arbitrary fixed priority for the complete sequence. This boundary coincides with the H200 authors' cluster-probing boundary. It does not identify the underlying mechanism on H100.

The two normalized sequences first differ at q=64. Only two labels differ, yet 29 of the 2,145 same-group relationships change. A partial observation through q=63 could give the impression of identical layouts.

## Reproduce

```text
python -B tools/hopper_order.py --check
python -B -m unittest discover -s tests -p test_hopper_order.py
python -B tools/hopper_order.py --labels 9 10 9 10 10 9
python -B tools/hopper_order.py --check --verify-files DIRECTORY
```

The third command demonstrates the fixed-cycle diagnostic on a synthetic sequence. Its longest compatible prefix has length five. For a different observation, supply one nonnegative group label per ordered position.

Only the final command needs external files. [The extractor](../tools/hopper_tables.py) checks the two original PDFs, named `2607.19922.pdf` and `2609.24270.pdf`, against the cited v1 file hashes. It uses Poppler's `pdftotext -layout` on individual pages, tested with version 25.07.0. Layout changes may prevent extraction. The [ordinary replay](../tools/hopper_order.py) uses only the derived numbers and Python's standard library.

## 中文摘要

两篇论文的 H100、H200 软件组关系在前 128 个 SM 编号上一致，完整组宽却不同。两份资料均显示编号 2、3 与 92、93 同组，所有预先固定的候选都把它们分开。即使放弃最后四对的归属，首组最多只有 8 对，另外两组已各有 9 对，三个模型从第一步就不符。

不预设起点，直接搜索任意固定轮转能解释的最长前缀，两份数据均为 62 对。此前在 q=24 出现的组缺席后又在 q=62 回来。该结果约束的是从软件编号推断组关系的方法。AD102 的 33→34 预测仍需同卡前后数据验证。没有新的开核观测。
