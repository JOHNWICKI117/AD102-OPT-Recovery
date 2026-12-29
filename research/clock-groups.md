# Six repeatable clock groups on one AD102

**中文摘要**　在一张 10de:2689 的 AD102 上，两种负载共 24 次启动均得到成员相同的六组，三组各 10 个 SM，另三组各 12 个 SM。先仅用时间区间分组，再对照 CUDA 分区和 CUPTI 逻辑 TPC 标签。全部 33 对 SM 都落在各自同一组。用 `(smid // 2) % 6` 判断两个 SM 是否同组，2,145 个无序对全部吻合。这个结果支持同板的活动 GPC 分组假设。物理 GPC 编号、被屏蔽 TPC 的位置和恢复能力仍未知。全局时间戳粒度较粗，区间交集不能证明精确同时执行。

## Question and result

A [separate block-index analysis](cta-order.md) tests the 3,168 previously unreported positions in the first 198 blocks of these 24 launches against the sequence suggested by the retained rows.

Can timing alone recover the six groups suggested by the [logical ordering model](logical-order.md)? On this board the answer was yes across **24 launches**. The same 66 SM labels split into three groups of 12 and three of 10. Both protocols used driver 621.24. They vary the workload on one system. Independent hardware replication remains open.

[H20 measurements on page 6 of arXiv 2611.13860](https://arxiv.org/pdf/2611.13860#page=6) motivated the equivalence-class test. Here a *clock group* is a set determined by interval overlap. An active graphics processing cluster (GPC) is a possible hardware interpretation. The experiment assigns no physical GPC numbers.

## Capture and selection

The [sampler](../benchmarks/clock_groups.py) launches 32 threads per block. Lane zero records the block index, recurrence result, entry and exit SM IDs, and four timestamps. Two global reads enclose two cycle reads around an integer multiply-add loop. An initial 256-iteration pilot failed the timer-order check and was discarded. Its cause remains undetermined.

| Protocol | Launches | Blocks per launch | Loop iterations | Blocks recorded | Blocks per SM per launch | Temperature before → after |
|---|---:|---:|---:|---:|---:|---|
| First | 12 | 4,096 | 2,048 | 49,152 | 61–63 | 43.43 → 43.86 °C |
| Replica | 12 | 1,536 | 4,096 | 18,432 | 23–24 | 43.89 → 44.42 °C |

Capture checks all 67,584 block indices and integer results, positive timer deltas, unchanged endpoint SM labels and 66 distinct SMs per launch. For each SM within each launch, retain the lexicographically smallest `(global_start, block_index)`. Subtract separate launch-wide origins for the global and cycle counters. The [public extract](../experiments/clock-groups.json) contains 1,584 rows.

[NVIDIA's PTX special register documentation](https://docs.nvidia.com/cuda/parallel-thread-execution/#special-registers) describes `%globaltimer` in nanoseconds and `%clock64` in cycles. Every retained global endpoint lies on a 1,024 ns grid relative to its launch origin. Every selected global start is zero. Ties limit temporal ordering. Nominal units do not establish resolution, and endpoint overlap alone cannot prove simultaneous instruction issue.

## Classification

1. Within a launch require distinct SM and block IDs and positive intervals. For global timestamps, require `min(G1) > max(G0)` across all retained rows.
2. Sort by cycle start. Merge intervals overlapping the current component, tracking its maximum end. A positive gap starts a new component. Reject touching boundaries.
3. Require `min(C1) > max(C0)` inside each component. This rejects chains without a common intersection. Compare sorted membership sets across launches. The procedure uses no target group count, minimum gap threshold or CUPTI labels.

Each range below spans the 12 launch results for its protocol. Within a launch, cycle overlap is the smallest common width among groups. The gap is the smallest distance between successive components on the cycle axis.

| Selection | Protocol | Global overlap (ns) | Minimum overlap (cycles) | Minimum gap (cycles) |
|---|---|---:|---:|---:|
| Retained block | First | 3,072 | 8,124–8,143 | 44,170,351–44,170,869 |
| Retained block | Replica | 6,144–7,168 | 16,442–16,463 | 43,556,736–43,557,139 |
| All-block envelope | First | 24,576–25,600 | 65,692–65,739 | 44,112,750–44,113,115 |
| All-block envelope | Replica | 18,432–19,456 | 49,631–49,730 | 43,523,312–43,523,747 |

Local controls using all blocks per SM from minimum start through maximum end recovered the same groups in 24/24 launches. Selecting a single block with the largest global start and lowest index to break ties also agreed 24/24. Every SM had ties at the earliest global reading, with 6–24 tied blocks in First and 3–24 in Replica. Choosing the highest index among those ties preserved every group.

An envelope can hide gaps. As a stricter check, merge the half-open intervals of each SM and sum the duration covered by every member of the group. All 72 group observations per protocol had positive shared coverage, spanning 65,692–65,800 cycles in First and 49,631–49,781 in Replica. Common global coverage across all 66 SMs matched the envelope overlap in each launch.

## Comparison after clustering

For each of the 2,145 unordered pairs of SM labels, compare observed co-membership with equality of two computed labels. Let `s` be the observed SM ID and `q = s // 2`. The scan tests `q % m` for every integer `m` from 1 to 33. Only 6 gives zero disagreements within that family.

| Label | Pair disagreements |
|---|---:|
| `q % 6` | 0 |
| `q % 2` | 724 |
| `q % 3` | 360 |
| `q % 12` | 180 |
| `s % 6` | 363 |
| `s // 11` | 603 |

Replaying the separate [CUDA green context and CUPTI observations](../experiments/green-map.json) places both members of every SM pair in the same clock group. The logical TPC ranges 0–4, 5–9, 10–14, 15–20, 21–26 and 27–32 correspond respectively to residues 3, 4, 5, 0, 1 and 2. These labels summarize the observed partition. Group sizes and numerical agreement alone cannot identify physical wiring, a shared clock source, disabled units or recovered cores. The pairs share SMs, so the 2,145 comparisons are dependent.

## Reproduction

```sh
python -B tools/replay_clocks.py
python -B -m unittest discover -s tests -p test_clocks.py
```

[Replay](../tools/replay_clocks.py) checks the published rows and summary with the Python standard library. The all-block controls require the original local captures. On the acquisition host, `--local` also checks that the retained rows can be regenerated from those captures.
