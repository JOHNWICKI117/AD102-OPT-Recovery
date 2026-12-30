# A second pass explains two H100 layouts but fails on H200

**A cyclic sweep over the remaining groups cannot generate the H200 measurement at any split.** This remains true even when the main sweep and the second pass can choose their group priorities independently. Under a more restrictive order, the two H100 examples have unique splits. These are retrospective fits to published group memberships. We do not know the actual device profiles.

## What the implementation establishes

The [GB10B implementation](https://github.com/LineageOS/android_kernel_nvidia_nvgpu/blob/3b3041e9cddbcff127005232972c6b0dfcc1641d/drivers/gpu/nvgpu/hal/gr/config/gr_config_gb10b_fusa.c#L562-L604) distinguishes the ordinary TPC order from a migration ID used for scheduling. Its [target](https://github.com/LineageOS/android_kernel_nvidia_nvgpu/blob/3b3041e9cddbcff127005232972c6b0dfcc1641d/drivers/gpu/nvgpu/common/gr/gr_config_priv.h#L221-L228) has [three GPCs with up to four TPCs each](https://github.com/LineageOS/android_kernel_nvidia_nvgpu/blob/3b3041e9cddbcff127005232972c6b0dfcc1641d/drivers/gpu/nvgpu/include/nvgpu/hw/gb10b/hw_proj_gb10b.h#L72-L85). We reconstructed the ordinary table for three positive counts. The [stable ascending sort](https://github.com/LineageOS/android_kernel_nvidia_nvgpu/blob/3b3041e9cddbcff127005232972c6b0dfcc1641d/drivers/gpu/nvgpu/hal/gr/config/gr_config_gb10b_fusa.c#L355-L388) sets priority. The [profile lookup](https://github.com/LineageOS/android_kernel_nvidia_nvgpu/blob/3b3041e9cddbcff127005232972c6b0dfcc1641d/drivers/gpu/nvgpu/hal/gr/config/gr_config_gb10b_fusa.c#L391-L505) reads the original count order. With MIG support off, only [two ten-TPC profiles](https://github.com/LineageOS/android_kernel_nvidia_nvgpu/blob/3b3041e9cddbcff127005232972c6b0dfcc1641d/drivers/gpu/nvgpu/hal/gr/config/gr_config_gb10b_fusa.c#L16-L29) use the special mask. Otherwise our projection uses all sorted counts as heights. A permutation such as 4,3,3 loses the special profile.

For both profiles the height word 0x432 gives 2,3,4 in low-nibble-first order. The [first sweep](https://github.com/LineageOS/android_kernel_nvidia_nvgpu/blob/3b3041e9cddbcff127005232972c6b0dfcc1641d/drivers/gpu/nvgpu/hal/gr/config/gr_config_gb10b_fusa.c#L267-L352) visits every group still above the current level once. It produces logical groups `012012122`. Another sweep assigns residual TPCs to singleton slots. The last [ordinary table](https://github.com/LineageOS/android_kernel_nvidia_nvgpu/blob/3b3041e9cddbcff127005232972c6b0dfcc1641d/drivers/gpu/nvgpu/hal/gr/config/gr_config_gb10b_fusa.c#L127-L150) entry per pair is as follows.

| Original counts | Singleton mask | Logical group | Internal TPC | Virtual group |
|---|---:|---:|---:|---:|
| 3,3,4 | 0x4 | 0 | 2 | 5 |
| 2,4,4 | 0x40 | 1 | 3 | 9 |

NVIDIA's [internal](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/b81d58ee0224d1d290bef1c080592b619e184042/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080internal.h#L1974-L2020) and [external](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/b81d58ee0224d1d290bef1c080592b619e184042/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080gpu.h#L3972-L4007) interfaces include per-group heights and a 32-bit singleton mask. [RM supplies profiles](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/b81d58ee0224d1d290bef1c080592b619e184042/src/nvidia/src/kernel/gpu/mig_mgr/kernel_mig_manager.c#L1605-L1619) for the [query path](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/b81d58ee0224d1d290bef1c080592b619e184042/src/nvidia/src/kernel/gpu/subdevice/subdevice_ctrl_gpu_smc.c#L42-L99). A declaration cannot tell us which heights or assignments these measured GPUs used.

## How to test every split

We extend the dimensions and allow arbitrary heights. Every residual TPC must have its own valid slot. A split b places positions 0 through b−1 in the first sweep. Count each label before b to obtain its height, then count it from b onward to obtain the residual. The first occurrence of each positive-height group fixes its relative priority. With ascending heights, absent groups go first, ordered by their first residual appearances. Regenerating both sequences thus tests feasibility without guessing physical names.

* **Sorted** requires nondecreasing total counts and heights in one common priority. Unknown original group names allow any tie order.
* **Shared** drops the total count constraint.
* **Free** permits independent priorities and drops both monotonicity constraints.
* **Grouped** is a separate hypothetical change that drains each residual group before the next.

The [previous comparisons](hopper-order.md) cover [H100 Table 4](https://arxiv.org/pdf/2607.19922#page=16) and [H200 Figure 3a](https://arxiv.org/pdf/2609.24270#page=5). We added the [114-SM H100 PCIe in Figure 17](https://arxiv.org/pdf/2609.24270#page=13) from the same paper as H200. The new extraction verifies IDs 0 through 113 exactly once and checks each adjacent even/odd pair. Its first 55 pairs are seven cycles of `0123456` followed by `123456`. The last two are `06`, matching the two differently shaded pairs in the figure. All labels denote first appearance among SM ID pairs, without any physical numbering.

| Measurement | Sorted cyclic | Shared cyclic | Free cyclic | Shared grouped | Free grouped |
|---|---:|---:|---:|---:|---:|
| H100, 132 SM | 62 | 62 | 60–62 | 62 | 60–62 |
| H100 PCIe, 114 SM | 55 | 55 | 49–55 | 55 | 55 |
| H200, 132 SM | none | none | none | 62 | 60–62 |

The two 132-SM examples have identical first 62 labels, with heights 4,8,8,8,8,8,9,9. Group 0 disappears at q=32 and returns at q=62. A single cyclic main sweep cannot include its return. For H200, b ≤ 59 leaves `7670` inside the suffix, repeating 7 before the first 0. For b from 60 through 62 the suffix is `670015`, `70015` or `0015`. Each repeats 0 before ever visiting 1 or 5. This excludes every second cyclic sweep. Grouped assignment fits at 62 only after relaxing the total order, since group 1 has nine members and group 2 has eight.

One boundary matters. At b=62 a full sweep gives `0150`. Assigning just one valid singleton, then restarting the sweep, gives `0015`. The [extra loop](https://github.com/LineageOS/android_kernel_nvidia_nvgpu/blob/3b3041e9cddbcff127005232972c6b0dfcc1641d/drivers/gpu/nvgpu/hal/gr/config/gr_config_gb10b_fusa.c#L324-L352) marks those remaining entries with an invalid virtual group. Neither special GB10B profile takes that path. Group membership alone cannot establish that this happened on H200.

## How much does a fit say?

Fix the first 62 labels and retain the multiset of total group sizes. Among 4,096 possible endings, only `0000` preserves the H100 sizes. For H200 there are 120. At b=62 the sorted cyclic and grouped variants admit one each, `0450` and `0045`. Shared priority admits ten each with zero overlap. Independent priorities admit 60 each with 20 in common. These counts measure ambiguity, without assigning probabilities.

On the [six earlier reports](bit-orders.md) and the local proxy the only sorted cyclic fit uses heights zero and one. It assigns nearly everything to the residual sweep.

| Input | Split | Required singleton slots | Positions where the within-group ordinal differs from the reported virtual value |
|---|---:|---:|---|
| AD104 | 3 | 20 | 3, 7, 11 |
| GA104 | 4 | 15 | 4, 9 |
| TU116 | 2 | 9 | 2, 5 |
| GA102 | 6 | 35 | unavailable |
| AD102 | 9 | 55 | unavailable |
| GA106 | 2 | 12 | none |
| Local AD102 proxy | 3 | 30 | unavailable |

If each slot requires a distinct bit in one 32-bit mask, the GA102 and AD102 archive fits exceed capacity. Equating the internal ordinal with the observed virtual value also fails in 7 of 67 available positions. Locally, priority `345012` leaves five residual members per group. This extreme allocation gives no evidence for a specific physical TPC or any change in STATUS.

## Reproduce offline

Run `python tools/skyline.py --check` and `python -m unittest discover -s tests -p test_skyline.py`. Independent forward enumeration checks every word with up to three groups, three visits per group and six total positions. Try `--counts 3 3 4` or `--membership 0120121220` separately. To re-extract Figure 17 with Poppler, run `python tools/skyline.py --verify-pcie path/to/2609.24270.pdf`. It checks the [pinned H200 PDF digest](../references/community/hopper-membership.json) before extraction. The default replay uses the numerical projection and requires no PDF.

中文摘要。两张 H100 的组序列可分别在第 62、55 对前切分。H200 即使允许两轮各自选择任意固定组序，仍无解。把余项按组连续分配，或只分配一个有效单例后重启并允许无效标签，才可在指定条件下拟合。此处比较的是公开测量的分组关系，未读得这些卡的真实配置。本机 33 对中需把 30 对归为单例，无法据此定位黄色 OFF。
