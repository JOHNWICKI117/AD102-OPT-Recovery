# What changed between 30 and 44 SMs on one TU104?

**Seven TPC positions became active in the published status data. Four belong to a newly active group. Three belong to groups that were already active.** The same report contains a separate 48-SM result with zero reported CUDA errors and a 3D failure. The available evidence supports a change in topology, leaves per-TPC OPT attribution unresolved and shows why SM counts alone cannot establish stability.

We compared [the original report](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/415), the [author's table](https://github.com/Tamat21/tu104-gpc0-software-unlock/blob/8cbb4c4f582e0aca918060cf17e769c10a8ea692/README.md#L51-L61), a single log and three numerical summaries. These are different views from one contributor. We rely on the contributor for board identity and cannot bind a CUDA run to a particular log line. No new device measurements were made.

## Count changes in the status data

The [TU104 layout](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L8540) has six groups with four positions each. All 24 printed status words share the upper bits 0x30. We interpret the low four bits, exclude groups marked disabled, and count two SMs per TPC as described by [NVIDIA](https://developer.nvidia.com/blog/nvidia-turing-architecture-in-depth/). A one in the table below denotes an **active** position. Bit zero represents TPC0. Each hex digit describes one group, ordered GPC0 through GPC5.

| Published observation | Active masks | Active TPCs | Expected SMs | SMs in CUDA summary |
|---|---|---:|---:|---:|
| [Initial status](https://github.com/Tamat21/tu104-gpc0-software-unlock/blob/8cbb4c4f582e0aca918060cf17e769c10a8ea692/evidence/flr_run3_loader.sanitized.log#L468-L471) | 0 E E E E D | 15 | 30 | [30](https://github.com/Tamat21/tu104-gpc0-software-unlock/blob/8cbb4c4f582e0aca918060cf17e769c10a8ea692/evidence/baseline_stock.json#L10-L40) |
| [Intermediate table only](https://github.com/Tamat21/tu104-gpc0-software-unlock/blob/8cbb4c4f582e0aca918060cf17e769c10a8ea692/README.md#L53-L61) | 0 F F F E D | 18 | 36 | unavailable in these files |
| [Later status](https://github.com/Tamat21/tu104-gpc0-software-unlock/blob/8cbb4c4f582e0aca918060cf17e769c10a8ea692/evidence/flr_run3_loader.sanitized.log#L474-L487) | F F F F E D | 22 | 44 | [44](https://github.com/Tamat21/tu104-gpc0-software-unlock/blob/8cbb4c4f582e0aca918060cf17e769c10a8ea692/evidence/baseline_44sm_unlocked.json#L10-L40) |
| [Separate summary](https://github.com/Tamat21/tu104-gpc0-software-unlock/blob/8cbb4c4f582e0aca918060cf17e769c10a8ea692/evidence/baseline_48sm_unlocked.json#L10-L40) | F F F F F F | 24 | 48 | 48 |

The first and last three snapshots in the log yield 15, 22, 22 and 22 TPCs. The [last snapshot](https://github.com/Tamat21/tu104-gpc0-software-unlock/blob/8cbb4c4f582e0aca918060cf17e769c10a8ea692/evidence/flr_run3_loader.sanitized.log#L558-L561) retains the 22-TPC mask. Where present, the enumerated group count goes from five to six. The three six-entry GR unit arrays contain 18 values beginning with 0xbadf. We exclude them from count and order analysis. Neither the 36-SM table nor the 48-SM summary constitutes an additional snapshot in this sequence.

* GPC0 accounts for four added positions. GPC1, GPC2 and GPC3 each add TPC0. No initially active position disappears.
* GPC4.TPC0 and GPC5.TPC1 remain off at 44 SMs. The diagnostic summaries mark both DEF. They account for the entire difference between the 44 and 48 summaries.
* The log provides group-level fields and the TPC status arrays used here. A paired, position-by-position OPT plane is missing. An OFF label in a matrix cannot supply it. The three changes in existing groups therefore stay separate from the [TU106 excerpt](../experiments/status-transitions.json), where three individual OPT and STATUS values change together.

### Is the intermediate table independently constrained?

There are 190 ways to place 18 active TPCs in the same five four-slot groups. Keeping all 15 initial members reduces this to ten ways to choose three of five gaps. Requiring only a subset of the 22-position endpoint with five nonempty groups gives 42 possibilities. Omitting a four-member group leaves exactly 18 members in four ways. Omitting a three-member group leaves 19 members in two ways, with 19 choices for the last omission.

Requiring both conditions leaves **one** intermediate mask. The original five groups must remain, and exactly 18 endpoint members are in those groups. Their mask matches the author's 36-SM table. This checks consistency under monotone growth and stable coordinates. The log alone does not demonstrate a separate 36-SM phase.

## A stronger test for AD102

For both [archived local history](../experiments/local-history.json) and the [separate screenshot](../experiments/screenshot.json), consider the same hypothetical change from 33 to 34 TPCs. Keep the same six active physical groups, six positions per group and stable bit numbering. The two layouts use different group numbers. We analyze them separately.

An exact final total of 34 leaves two inactive positions out of 36. If r previously active positions disappear, r+1 of the three original gaps must become active. The count is C(33,r) × C(3,r+1). Two of the three initial gaps are labeled OPT and one RECONF.

| Lost positions | Changed STATUS bits | Possible final masks | With sorted counts 5,5,6,6,6,6 | Masks with 0 / 1 / 2 former OPT positions now active |
|---:|---:|---:|---:|---:|
| 0 | 1 | 3 | 3 | 1 / 2 / 0 |
| 1 | 3 | 99 | 84 | 0 / 66 / 33 |
| 2 | 5 | 528 | 453 | 0 / 0 / 528 |

**Three changed bits force at least one old OPT position to become active. Five force both.** This is a statement about STATUS at previously classified positions. It cannot establish that OPT itself changed. The counts describe possible masks, without assigning probabilities.

With only the total and fixed groups, observing one candidate newly on leaves C(35,2) = 595 masks. Observing one position still off leaves 35. Observing **two distinct positions still off** determines both final gaps and therefore the entire active set. This is also minimal for individual position checks under these assumptions. A driver SM count alone does not establish the required physical total, fixed group mask or stable coordinates.

We withheld all post-change individual values except the two original OPT positions and checked the resulting prediction against each complete STATUS vector.

| Pair | OPT positions still off | Predicted and observed addition | Group mask evidence |
|---|---|---|---|
| [A](../experiments/community-a.json) | GPC6.TPC0, GPC7.TPC0 | GPC8.TPC0 | Same nonempty STATUS rows, group mask absent |
| [C](../references/community/c-paired.json) | GPC4.TPC0, GPC5.TPC0 | GPC6.TPC0 | Same explicit STAT_GPC at both endpoints |

Both changes occur at the former RECONF position. This retrospective check provides no yellow OPT recovery and no physical-to-logical SM identity. For A, the fixed-group interpretation is conditional on the six nonempty rows representing the same groups.

## What the throughput numbers establish

The [performance table](https://github.com/Tamat21/tu104-gpc0-software-unlock/blob/8cbb4c4f582e0aca918060cf17e769c10a8ea692/README.md#L71-L76) distinguishes two 30-SM baselines. The file named `baseline_stock.json` matches both numbers in the **overclocked** row. That match alone cannot establish which clocks were configured. Dividing the 44-SM result by each baseline gives different ratios.

| Reference for 44 SMs | FP32 TFLOPS | WMMA TFLOPS | FP32 ratio | WMMA ratio |
|---|---:|---:|---:|---:|
| Stock row | 7.42 | 29.76 | 1.3235× | 2.6153× |
| Stock + OC row and 30-SM JSON | 7.88 | 31.74 | 1.2462× | 2.4521× |
| 36-SM row | 8.45 | 71.82 | 1.1621× | 1.0837× |
| 44-SM result | 9.82 | 77.83 | 1× | 1× |

Using the stock row, reported WMMA throughput **per SM** increases by a factor of 2.0111 from 30 to 36, then falls to 0.8866 of its previous value from 36 to 44. The larger proportional gain precedes the extra group in the table. The aggregate factor of 2.62 cannot be attributed to that group alone.

### Do the reported rates and clocks fit the same window?

For conventional dense FP32 FMA, the [Turing SM](https://developer.nvidia.com/blog/nvidia-turing-architecture-in-depth/) has 64 FP32 cores. [CUDA arithmetic throughput](https://docs.nvidia.com/cuda/archive/12.5.1/cuda-c-programming-guide/index.html#arithmetic-instructions) and two operations per FMA give an upper envelope of 128 FLOP per SM per cycle. The minimum average MHz at that peak is the reported TFLOPS × 10⁶ / (128 × SM count).

| SMs | Reported FP32 MHz | Minimum FP32 MHz | Fraction of peak at reported clock | WMMA MHz | Implied WMMA FLOP per SM per cycle |
|---:|---:|---:|---:|---:|---:|
| 30 | 1,717 | 2,052.08 | 119.52% | 2,070 | 511.11 |
| 44 | 1,950 | 1,743.61 | 89.42% | 1,950 | 907.11 |
| 48 | 1,710 | 2,031.25 | 118.79% | 2,055 | 1,015.92 |

At 30 and 48 SMs the reported FP32 clock cannot be the effective mean clock for the stated work and time under this model, even allowing ±0.005 TFLOPS and ±0.5 MHz rounding. A single telemetry sample could come from a different interval. Resolving this requires the timed operation count, elapsed time and synchronized clocks.

For mixed FP16 input and FP32 accumulation, [NVIDIA's TU104 Table 4](https://www.nvidia.com/content/dam/en-zz/Solutions/design-visualization/technologies/turing-architecture/NVIDIA-Turing-Architecture-Whitepaper.pdf#page=65) implies about 512 and 1,024 FLOP per SM per cycle for two different TU104 products. The script compares both as sensitivity checks. Neither figure determines the configuration of this particular board.

All three summaries report matching driver counts and distinct SM ID counts, plus zero in four CUDA check fields. The [author's separate 3D tests](https://github.com/Tamat21/tu104-gpc0-software-unlock/blob/8cbb4c4f582e0aca918060cf17e769c10a8ea692/README.md#L102-L107) report a failure at 48 SMs and different failures for the two 46-SM configurations. The short 44-SM run cannot establish long-term stability. We lack per-SM raw output and an independent CPU comparison.

## Reproduce offline

Run `python tools/tu104_pair.py --check` and `python -m unittest discover -s tests -p test_tu104_pair.py`. They use the [numerical projection](../references/community/tu104-pair.json) and existing AD102 data. The tests include direct subset enumeration and an independent exhaustive check of the counting algorithm on three two-bit groups.

To verify against the five original files, supply the root directory of [the pinned source revision](https://github.com/Tamat21/tu104-gpc0-software-unlock/tree/8cbb4c4f582e0aca918060cf17e769c10a8ea692) to `python tools/tu104_pair.py --verify-files PATH`. The script checks exact byte lengths and SHA-256 digests before extracting the table, the three summaries and the four log snapshots. Preserve original line endings. No device calls or downloads are needed for the default replay.

中文摘要。TU104 的 30 到 44 SM 变化可拆成整组四个 TPC 和原有三组各一个 TPC。逐位 OPT 成对值仍缺失。两份 AD102 对照中，原 OPT 位置均保持关闭，新增位置均属原 RECONF。若六组及位序不变，33 到 34 个 TPC 时有三位 STATUS 改变就意味着至少一个原 OPT 位置转开，五位改变则两个都转开。仍须另查 OPT 原值及计算正确性。
