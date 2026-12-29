# Recovering SM pairs from the first 198 block indices on AD102

**中文摘要**　在同一张 66 SM 的 AD102 上，29 次全卡启动的前 198 个线程块都有相同的位置关系。相隔 99 的两个块落在同一逻辑 TPC 的不同 SM。只根据先前的 CUPTI 分组检查 197 个非零循环位移，只有 99 全部成立。33 次单 TPC 分区的前 6 个块也符合相应的缩小模型。把规律延伸到整个网格会错 46,201 个位置。这能核对软件分组，不能确定物理槽位、证明旧成员跨阶段身份或证明开核。

## What repeated

Across 29 full-device launches with 32 threads per block, the same sequence predicts **every SM label at block indices 0 through 197**. Three consecutive indices have the same SM. The SM sequence runs through the even labels in ascending order followed by the odd labels. The first 99 blocks cover one member of every pair. The next 99 visit their partners in the same order.

For index `i = blockIdx.x`, the formula on this device is

    s(i) = 2 * ((i // 3) % 33) + ((i // 99) % 2)

This concerns block indices. It gives no temporal order of issue or completion. NVIDIA defines [the CTA identifier within a grid](https://docs.nvidia.com/cuda/parallel-thread-execution/#special-registers-ctaid) and describes [the SM identifier](https://docs.nvidia.com/cuda/archive/12.5.1/parallel-thread-execution/index.html#special-registers-smid) as a volatile observation. These runs checked equal SM labels at the recorded endpoints. A migration between the two reads could go unseen.

### How much was known in advance?

The [clock projection](clock-groups.md) retained one row per SM, chosen by minimum global start and then block index. Its 1,584 rows suggested the formula. The [test specification](../experiments/cta-forecast.json) was fixed locally before scoring the remaining positions in this analysis. The archived buffers already existed. There was no prospective hardware trial or public preregistration.

* All **3,168** other first-period clock positions matched, 132 in each of 24 launches. Selection by minimum time had already used the full buffers. These positions are correlated with the discovery sample.
* The separate [lane and affinity kernels](affinity.md) matched **990/990** first-period positions across five launches.
* Using the earlier [CUPTI pair table](../experiments/green-map.json) to determine eligibility, all 33 single-pair contexts matched **198/198** positions. For pair `q` the six labels are three copies of `2q`, then three of `2q+1`.
* Among these 5,940 positions including discovery rows, cyclic ascending SM labels missed 5,750. Cycling through even and then odd labels one block at a time missed 5,692. All captures come from one device. Launches and blocks are not independent boards.

### Pairing without assuming consecutive SM numbers

Use the **prior** logical TPC label of each SM from the CUPTI table. Test each circular displacement from 1 to 197 on the first 198 positions. At every index require the displaced SM to differ and both SMs to share the same logical TPC. Only displacement **99** passes. The search makes no arithmetic assumption about which SMs are partners. Each of the five archived lane and affinity streams can be checked directly. The clock prefix digests match the same sequence.

Taking indices `3j + 1` and `3j + 100` for `j = 0..32` recovers the 33 distinct pairs without using any of the clock anchor positions. The first pair has CUPTI bit 15. In 32 of the 33 positions, the bit differs from `j`. This procedure checks an ordering against an existing software partition. It cannot assign a physical GPC or distinguish two equally sized rows permuted together.

## Where the prediction breaks

Each prefix length below is the **index of the first error**, counting from zero. A whole-grid error means an incorrect SM ID at one block index. The bound runs use a period of 6 and all others use 198.

| Archived workload | Launches | Exact prefix lengths | Whole-grid errors | Positions |
|---|---:|---|---:|---:|
| Clock, 2,048 loop iterations | 12 | 1,584 in all | 29,710 | 49,152 |
| Clock, 4,096 loop iterations | 12 | 1,340 in all | 2,304 | 18,432 |
| Lane | 2 | 879 in both | 4,325 | 6,144 |
| Affinity | 3 | 870, 879, 897 | 6,458 | 9,216 |
| Single-pair affinity | 33 | 48–56 | 3,404 | 8,448 |
| **Total** | **62** | | **46,201** | **91,392** |

The first clock workload breaks at exactly 24 blocks per SM. The shortest single-pair prefix also ends at 24 per SM. NVIDIA lists [an Ada maximum of 24 resident blocks per SM](https://docs.nvidia.com/cuda/ada-tuning-guide/index.html#occupancy). The match is suggestive. Occupancy was not measured and the other full-device kernels diverge earlier. No single saturation boundary fits the table.

### An exploratory fit to the 1,536-block case

The second clock workload is a useful counterexample to equating a failed prediction with randomness. All 12 complete SM sequences have the same digest. At index 1,340 the forecast says SM 35 and the capture gives 37. The last two periods, one partial, have 45 and 147 misses respectively in every launch.

A **post hoc** model reproduces those 1,536 assignments. Choose an SM with the fewest blocks assigned so far, breaking ties by the even-then-odd order. With more than 198 blocks left assign three to that SM. With 133–198 left assign two. Otherwise assign one. This yields 446 triples, 33 doubles and 132 singles. The result has 24 assignments on 18 SMs and 23 on the other 48. A [second implementation](../tests/test_cta_order.py) reconstructs the sequence by ranges. The thresholds were inferred from this grid. The same algorithm misses 29,716 positions on the longer clock workload. Other explanations remain possible.

## A separate prediction for the arithmetic workloads

The first 33 single-pair affinity launches all matched at least 48 positions. We then [fixed a second prediction](../experiments/cta-transfer.json) before scoring two previously archived [matrix and FMA workloads](partition-math.md). Each had 33 one-pair launches of 256 blocks. For each partition, use its CUPTI bit to look up the old pair and decode one placement bit per block, least significant bit first. Predict eight repetitions of three lower and three upper SM assignments.

Both workloads passed the first six and the first 48 positions in every launch, **3,168/3,168** predicted positions overall. This separate test adds 66 launches to the 62 in the table. It used the same board. The old byte-for-byte arithmetic checks remain separate from placement.

| Additional archive | First miss index × launch count | Errors over all 8,448 positions |
|---|---|---:|
| Integer inputs | 48 × 21, 49 × 8, 50 × 4 | 3,440 |
| Precision inputs | 48 × 13, 49 × 14, 50 × 4, 51 × 1, 54 × 1 | 3,426 |

None of the 33 matched partitions repeated its entire 256-block sequence across the two arithmetic runs. This rules out using the full stream as a stable signature of that pair even on this device.

## What a 34-pair observation could test

For a hypothetical contiguous 68-SM measurement, replacing 33 with 34 changes the first differing prediction at index **99** from SM 1 to SM 66. The proposed partner distance becomes **102**. Combining this with the [conditional A/C ordering model](ad103-order.md), the four possible new first-turn pairs would start at indices 0, 3, 6 or 9 and their partners at 102, 105, 108 or 111. No such 68-SM launch was measured here. A permutation of physical slots can leave every index prediction unchanged. [Cross-stage identity requirements](pair-anchors.md) quantify the missing evidence.

## Reproduce

    python -B tools/cta_order.py --check
    python -B -m unittest discover -s tests -p "test_cta_order.py"

The [summary](../experiments/cta-order.json) stores per-launch clock error bins, first misses and SHA-256 of the prefix and whole SM sequence, encoded as one byte per block index. Public replay checks the clock anchors, predicted prefixes, bin bounds and the full 1,536-block fits. It rescores all five full-device transfer streams and 33 bound streams from earlier public records. For 4,096-block clock runs the individual tail labels remain private. Their aggregate error counts cannot be independently reconstructed from hashes. Local replay with `--local` verifies the timing files and rescores every block. Neither path launches GPU work.
