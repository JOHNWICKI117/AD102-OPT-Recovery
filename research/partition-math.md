# Matrix and FMA checks across 66 scheduled SMs

## Experiment 1 · Integer inputs

On one AD102 RTX 4070 Ti SUPER, all **1,892,352 arithmetic results** matched their CPU references bit for bit. The mixed kernel sampled 66 distinct SM IDs across 33 two-SM partitions. Each ID appeared in 120–136 warps. This establishes a short correctness baseline for the units visible during this run. The experiment found no additional SMs.

The [public record](../experiments/partition-math.json) contains the partition observations, input and output digests, and a compact record of warp placement. The run used driver 621.24, CUDA driver API 13050 and compute capability 8.9. Temperature readings before and after were 42.45 °C and 42.90 °C. Two readings cannot establish peak temperature or sustained stability.

### What was compared

Each of the 33 mixed launches issued 256 blocks of one warp each. Across 8,448 warps, 270,336 threads returned six arithmetic words apiece. The final word holds two FP16 values. The totals below exclude the 33 separate placement probes and two whole-device controls.

| Operation | Results per thread | Results checked | Bitwise mismatches |
|---|---|---|---|
| FP16 matrix inputs with FP32 accumulation | 4 | 1,081,344 | 0 |
| FP32 fused multiply-add | 1 | 270,336 | 0 |
| Packed FP16 fused multiply-add | 2 | 540,672 | 0 |

The [CPU reference](../benchmarks/partition_math.py) seeds PCG64 with `7801 + 101 * partition`. It generates all 16 × 16 left matrices and then all 16 × 8 right matrices using integers from −7 through 7. Each warp computes one 16 × 8 product. The reference accumulates in signed 64-bit integers and packs results according to the [PTX matrix fragment layout](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#warp-level-matrix-fragment-mma-16816-float).

The [kernel](../tools/green_math.hpp) also evaluates `1.5 × x − 4` in [FP32](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#floating-point-instructions-fma), where `x` is the local thread index plus 8,192 times the partition index. The [packed half operation](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#half-precision-floating-point-instructions-fma) multiplies corresponding halves of the first A and B words, adding +0.5 to the low product and −0.5 to the high product.

**Precision limit.** Every partial dot product has magnitude at most 784. All these integers fit exactly even in FP16. The two FMA paths also have exactly representable products and sums in their respective formats. These vectors therefore cannot distinguish fused from separate rounding or determine the internal precision of [matrix accumulation](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#warp-level-matrix-instructions-mma). The run measures functional agreement. It provides no throughput or instruction timing data.

### How each warp was attributed

The [collector](../tools/sm_partitions.cpp) launched a placement probe and the mixed kernel on the same stream for each green context. The 33 [CUPTI context records](https://docs.nvidia.com/cupti/13.5.1/api/structCUpti__ActivityGreenContext3.html) identify allocated logical TPCs. The mixed kernel supplied its own pair of [PTX SM ID samples](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#special-registers-smid) per thread. For every partition, the set of sampled IDs matched the probe's pair. All 32 lanes within each warp agreed. No sampled ID changed, and every thread index and partition tag matched.

For example, partition 0 mapped to logical TPC 15. Its mixed kernel recorded 132 warps on SM 0 and 124 on SM 1. All 33 logical TPC-to-SM pairs agreed with both the [initial map](../experiments/green-map.json) and the [repeat](../experiments/green-repeat.json). The samples identify execution locations at the instants of the reads. They cannot rule out intervening migration or establish physical GPC coordinates, continuous board identity across runs, or the condition of disabled units.

## Experiment 2 · Rounding controls

The [precision run](../experiments/partition-precision.json) repeated the 33 partitions with [inputs chosen to distinguish rounding rules](../benchmarks/precision_cases.py). Each of the 66 sampled SM IDs appeared in 124–132 warps. All 33 pairs matched both earlier maps. All 1,892,352 scalar results agreed bit for bit with the new references, bringing the two experiments to **3,784,704 checked values**.

| Operation | Alternative CPU calculation | Values differing from the reference | GPU values matching the alternative |
|---|---|---|---|
| Matrix product | Round the final dot product to FP16 and widen to FP32 | 1,081,344 | 0 |
| FP32 FMA | Round the product to FP32 before addition | 270,336 | 0 |
| Packed FP16 FMA | Round each product to FP16 before addition | 540,672 | 0 |

The FP32 path loads a per-thread addend. Its product lies halfway between adjacent FP32 values. Both FP16 components cross a power-of-two boundary after adding their biases. Matrix inputs are integer multiples of 1/512. Each exact dot product has an odd numerator over 2¹⁸, and every partial sum fits FP32. These results rule out the listed alternatives for these inputs. The matrix control leaves the precision of individual intermediate steps unresolved.

### Where the SM reads occur

The [offline assembly check](../tools/cuda_offline.py) used NVIDIA `ptxas` and `nvdisasm` 13.5.37 for `sm_89`. Offsets are relative to the kernel start.

| Branch | S2R reads of SR_VIRTUALSMID | Arithmetic in instruction order |
|---|---|---|
| Integer | `0xa0`, `0xb0` | HMMA `0x110`, FFMA `0x120`, HFMA2 `0x130` |
| Precision | `0xb0`, `0xd0` | FFMA `0x100`, HMMA `0x110`, HFMA2 `0x120` |

Both reads precede all three arithmetic instructions in both offline builds. The driver compiled the PTX separately at runtime. Its instruction order remains unknown. Equal SM samples cannot establish uninterrupted residency through the arithmetic.

To reproduce the assembly check on Windows, run these commands from the repository root. The first downloads the pinned tools into the project cache. The other two operate offline without launching GPU work.

```text
python -B tools/cuda_offline.py --fetch
python -B tools/cuda_offline.py --math
python -B tools/cuda_offline.py --precision
```

## Reconstruct the bytes offline

Run from the repository root with Python and NumPy. The local check used Python 3.14.3 and NumPy 2.5.5. Public replay needs no GPU or private logs.

```text
python -B tools/replay_partition_math.py --compare experiments/green-map.json --compare experiments/green-repeat.json
python -B tools/replay_partition_math.py --file experiments/partition-precision.json --compare experiments/green-map.json --compare experiments/green-repeat.json
python -B -m unittest discover -s tests -p "test_partition*.py"
python -B -m unittest discover -s tests -p "test_precision*.py"
```

The [decoder](../tools/replay_partition_math.py) regenerates the inputs and six expected arithmetic words. It restores the local thread index, two SM samples and partition index for each thread. Each partition stores 256 placement bits in `upper_sm_bits`, least significant bit first within each byte. A set bit selects the larger SM ID. The 33 bitmaps occupy 1,056 bytes before hexadecimal encoding.

Reconstruction relies on the capture checks that accepted equal arithmetic words and matching SM samples. Replay verifies per-partition arithmetic digests and both full SHA-256 values. Adding `--local` checks the saved record against the original capture when available. In separate local comparisons for each experiment, all 8,650,752 input bytes and 10,813,440 output bytes matched the corresponding original files. The public archive supports consistency checks against those digests. It cannot independently authenticate the capture or recover arbitrary failing outputs.

## Optional Windows measurement

For a fresh run on a compatible 66-SM 2689 device, follow the [Windows build prerequisites](green-contexts.md#reproduction). Replace `BDF` with the selected PCI address. Each command runs GPU work and saves a separate capture under `dumps`.

```text
python -B tools/collect_green.py math BDF
python -B tools/collect_green.py precision BDF
```

To check each run against its original files, replace the directory placeholders with the corresponding paths printed by the collector.

```text
python -B tools/replay_partition_math.py --file MATH_RUN/math.json --local
python -B tools/replay_partition_math.py --file PRECISION_RUN/precision.json --local
```

## 中文摘要

本次整数输入实验覆盖 33 个双 SM 分区，实际采样到 66 个 SM 编号，每个编号对应 120–136 个线程束。矩阵、FP32 和双路 FP16 共 1,892,352 个结果与 CPU 参考逐位一致。公开记录可离线重建输入与输出，已与本地原件逐字节核对。整数样本无法判别内部累加精度或融合舍入，也无法证明持续稳定、物理位置或新增 SM。

第二组实验使用能区分舍入方式的输入。1,892,352 个结果均与参考值逐位一致，没有一个符合对应的分步舍入或矩阵结果最终降为 FP16 的对照。两组合计核对 3,784,704 个标量。矩阵内部各步的精度仍无法确定。两份离线编译结果中，两次 SM 编号读取均排在算术指令之前。驱动实际 JIT 排序未知，采样值相同无法证明运算全程未迁移。
