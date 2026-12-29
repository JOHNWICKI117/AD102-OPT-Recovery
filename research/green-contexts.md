# Mapping 33 logical TPCs to the SMs that executed work on AD102

**The logical TPC in CUPTI cannot be inferred by halving the observed SM ID on this board.** That shortcut failed for 32 of 33 pairs. A direct single-resource experiment and a second reconstruction using six overlapping groups agreed on every pair. The table describes the 66 SMs already visible to the CUDA driver.

[Redacted observations and map](../experiments/green-map.json) · [Replay code](../tools/replay_green.py) · [Negative controls](../tests/test_green.py) · [Interactive report](logical-pairs.html)

| Split index | CUPTI logical TPC | PTX SM IDs observed |
|---:|---:|---|
| 0 | 15 | 0, 1 |
| 1 | 11 | 10, 11 |
| 3 | 0 | 30, 31 |
| 32 | 32 | 64, 65 |

## What was measured

One Windows RTX 4070 Ti SUPER, PCI device 2689, CUDA driver API 13050, driver 621.24, compute capability 8.9. No other NVIDIA GPU was enumerated at collection. Each of the four processes used the same selected PCI address, checked CUDA and NVML device identity in memory before and after its run and retained only the equality result locally. Cross-run hardware identity cannot be independently checked from the public records.

The device reported a single locality domain with 66 SMs. It reported a minimum SM partition size of two and co-scheduling alignment of two. CUDA returned 33 two-SM resources. We created one short-lived green context at a time. A separate stream-resource query checked the size before the launch. See [the CUDA Green Contexts API](https://docs.nvidia.com/cuda/cuda-driver-api/cuda_driver_api/group__CUDA__GREEN__CONTEXTS.html) and [SM resource semantics](https://docs.nvidia.com/cuda/cuda-driver-api/cuda_driver_api/structCUdevSmResource.html).

The trace uses [NVIDIA CUPTI GreenContext3](https://docs.nvidia.com/cupti/api/structCUpti__ActivityGreenContext3.html). The set bits in its array of 32-bit words identify logical TPCs. Matching the CUPTI context ID in each launch to the activity record inside that same process avoids relying on buffer order. Neither a split index nor an activity record index is used as a TPC ID. Context numbers are local join keys and can repeat across processes. We recorded 72 activities, zero reported drops and zero callback errors.

| Process | Selected launches | What is independently checked |
|---|---:|---|
| Forward singletons | 33 | One logical mask bit and two observed SM IDs per launch |
| Reverse singletons | 33 | Same result when contexts are created in the opposite order |
| CUPTI disabled | 33 | Same split-index to SM mapping. No TPC labels are imputed |
| Overlapping groups | 6 | Recover each logical TPC to SM pair again by group membership alone |

Each process also ran two whole-device controls. Each control saw all 66 SM IDs. Across 113 launches, 1,728,512 thread outputs were compared against exact CPU values, including 1,204,224 from selected partitions. A thread computes one FP32 fused multiply-add on a small integer derived from its index and seed. We checked its index, result, and two samples of [PTX %smid](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#special-registers-smid). The output and index checks found zero discrepancies. The two sampled IDs never differed. They cannot exclude migration between reads. These are short functional checks, not a sustained load, performance benchmark or test of disabled units.

## Second sweep

The [second four-process sweep](../experiments/green-repeat.json) checked the selected adapter's identity and CUDA LUID in memory across all four runs as well as within each run. It used [this version](https://github.com/JOHNWICKI117/AD102-OPT-Recovery/tree/cc675034f96dabd65d20621ca6d25e0d34814b04). All 33 TPC assignments and all 33 SM pairs matched the first sweep across another 113 launches. Halving an SM ID did identify the other member of its pair on this system. As a prediction of the CUPTI TPC label that calculation failed for 32 pairs. The CUPTI activities describe allocation. Execution evidence comes from the thread outputs. The [mixed arithmetic run](partition-math.md) sampled both SM IDs of each pair again.

Use `python tools/collect_green.py suite BDF --expect-sm 66` to collect all modes with the added identity checks. The option `--expect-sm 68` requires a device already reporting 68 SMs and changes no device configuration. The 68-SM replay has only synthetic test coverage. On this system the precondition rejected 68. For an offline comparison use `python tools/compare_green.py experiments/green-map.json experiments/green-repeat.json`.

## Six overlapping groups as a second measurement

For partition index p from 0 to 32 assign the nonzero six-bit code `1 + ((17 * p + 5) % 63)`. Launch k combines the resources whose code has bit k set. The six sizes observed were **30, 32, 36, 36, 34 and 32 SMs**. Each group comes from the same split, and a fresh CUDA resource descriptor is generated for each launch.

The decoder first builds one membership code per SM using only the histograms, and one per TPC using only the CUPTI masks. It joins equal codes without consulting the singleton table or assuming any ordering of SM IDs. All 33 TPC codes are distinct, and exactly two SMs match each. The final comparison with both singleton results and the original group selection agrees in all 33 cases. This checks a second measurement pattern on the same software stack. It does not independently validate the physical meaning of the driver's numbering.

## Limits of physical attribution

NVIDIA's [public GR header](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080gr.h#L1144-L1192) distinguishes logical GPC, local TPC, global TPC, global SM and virtual GPC orderings. Its description of the virtual GPC order explicitly considers the number of enabled TPCs. It separately describes a [physical GPC mask by syspipe](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/f6913565e860631c94879f463d0f3e0a7e7da9e2/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080gr.h#L1753-L1771). These are definitions in NVIDIA's open kernel module source. They do not establish a matching Windows user-mode API or prove which scheme CUPTI uses internally.

A sequence of group sizes can agree with an old capture without proving the current physical labels. A CUPTI logical mask contains allocated units only. It carries no OPT, RECONF, DEFECTIVE or DISABLE_CP classification. A future change from 66 to 68 scheduled SMs could also renumber previously visible units. A new logical ID alone cannot identify a particular recovered physical TPC.

## Reproduction

For offline replay run `python -B tools/replay_green.py --check` from the repository root with Python 3.11 or newer. No GPU, NumPy, driver or network is needed. The replay joins the published records and recomputes the map. The CPU element checks were performed during capture. Their reported mismatch counters are included, individual floating-point outputs are not.

For an optional new Windows run, use a machine with a supported driver, MSVC x64, a Windows SDK and PowerShell. `python tools/green_sdk.py --fetch` obtains the hash-pinned official Windows toolkit files in the project cache without installing software system-wide. No third-party drivers or firmware are distributed. CUDA and CUPTI remain subject to NVIDIA's terms. Substitute your own device address for BDF.

```text
python tools/collect_green.py info BDF
python tools/collect_green.py trace BDF
python tools/collect_green.py reverse BDF
python tools/collect_green.py plain BDF
python tools/collect_green.py pooled BDF
```

Keep the four run folders printed by the last four commands for replay. The first three workload runs used [the original single-resource build](https://github.com/JOHNWICKI117/AD102-OPT-Recovery/tree/69852692472705390cfef191123ea64de413cbfb). The pooled build adds selection by membership. Build hashes and two temperature samples per process are in the public evidence. Only this one 66 SM card was tested. Driver or topology changes can alter the observed ordering.

## 中文摘要

本机 33 个逻辑 TPC 的 SM 对应关系已经逐组实测。正序和逆序各建立 33 个 CUDA 分区，按上下文编号关联本进程的 CUPTI 分配记录与实际执行线程。关闭追踪重复运行后，所有分区对应的 SM 对均未变。六次交叉分组完全不依赖前面生成的配对表，也能从出现在哪几轮中重建相同的 33 对。113 次启动共检查 1,728,512 个线程输出，FP32 结果和索引零差异。

第二轮完整复测增加了跨进程适配器身份核验，另做 113 次启动，33 对均与第一次相同。混合计算又单独记录了每个 warp 的归属。逻辑 TPC 0 实际对应 SM 30、31，逻辑 TPC 15 对应 SM 0、1。SM 编号整除二能将它们正确配对，但用所得商预测逻辑 TPC 标签会错 32 组。这里的逻辑编号无法定位原始物理 GPC。**本轮仍为 66 SM，已验证的新增 SM 为零。**
