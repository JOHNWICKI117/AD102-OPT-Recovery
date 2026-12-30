# AD102 topology and CUDA evidence

**No verified yellow OPT recovery.** The measured RTX 4070 Ti SUPER exposes **66 SMs and 8,448 cores**. This repository separates the physical positions in archived observations from the compute units that ran work on the measured card. It includes offline analysis, a diagnostic wording patch, and user-mode CUDA tests. There is no device unlocker in this repository.

[中文研究摘要](research/round2.md) · [Raw status comparisons](experiments/status-transitions.json) · [Seven layouts](research/layouts.md) · [Source provenance](research/provenance-review.md) · [CUDA results](benchmarks/README.md)

[Explore the offline HTML comparison](research/evidence.html) · [13 intermittent matrix checks](benchmarks/repeatability.md)

## Which TPCs actually changed?

**[A TU104 report gains seven TPCs, four in one newly active GPC and three in existing groups](research/tu104-pair.md).** Its per-TPC OPT values remain unpaired. On AD102, a gain from 33 to 34 TPCs can hide one or two losses. With the same six physical groups and an exact final total, just two positions confirmed still off uniquely determine the final active mask. Both archived AD102 comparisons leave the two OPT positions off.

## Can TPC masks predict the order of SM pairs?

**[Two H100 layouts fit a two-stage order, but H200 rules out the same explanation](research/skyline.md)**. The H100 cases switch at pair indices 62 and 55 under a generalization of a published GB10B algorithm. The H200 sequence fails at every split even with two arbitrary cyclic priorities. On the local AD102, a fit would require treating 30 of 33 pairs as singletons.

**[The last visits to a group predict its PES sizes](research/pes-inverse.md)** under a particular scoring and tie rule. All 33 archived groups admit this reconstruction. A reversed tie rule fits six. The local software observations narrow 216 possible gap triples to 96 under a shared map, or eight if we also import a published AD102 position map. Neither approach establishes physical TPC identity.

**[Two global positions could distinguish four explanations](research/bit-orders.md)** on a particular 64-TPC AD102 layout. All four fit the same 172 published pair coordinates. Only the local ranks at positions 20 and 21 together distinguish them with two observations, even if the two short groups exchange physical slots. No matching order table has been observed for that layout.

[Six archived reports show why the index matters](research/pes-index.md). At AD102 index 0 the PES count is three but the PPC mask is zero. Index 11 has the reverse pattern. A logical row and a physical slot can have the same numeric index and refer to different groups.

**[The first 198 block indices reproduce all 33 SM pairs](research/cta-order.md)** in 29 archived full-device launches on one AD102. A displacement of 99 uniquely matches the prior CUPTI grouping. In a separate test, 66 single-pair matrix and FMA launches matched all 3,168 predicted early positions. The sequence breaks down later.

**[Which measurements could locate a newly active TPC?](research/pair-anchors.md)** Under the A/C ordering model, three carefully chosen cross-stage identities can suffice while 22 arbitrary ones can still leave two answers. Without a within-group order, five surviving members of the growing group must be identified. The available software observations lack this independent identity.

**[Two Hopper measurements reject the same extrapolation](research/hopper-order.md).** The first 62 adjacent pairs fit a fixed cycle of groups on both chips. A group last seen at position 24 returns at position 62. The comparison tests software grouping, with no assumed physical slot numbers.

**[The 33 TPC representatives from an AD103 match our AD102 software coordinates](research/ad103-order.md).** A repeated first-SM table cannot verify odd SMs. In two separate AD102 comparisons, the models place a newly active bit at global TPC index 0 through 3, conditional on the ordering assumptions. The post-change order is still unmeasured.

**[Four group labels could distinguish three ordering models on AD103](research/scg-order.md).** A replay of the published SCG score exposes a local numbering assumption that fails on every GA106 group. A variant using a virtual index fits the known pairs. The four-label test is a prediction, with no matching AD103 observation yet.

**[A GA106 record with a missing middle bit breaks both predictions](research/ga106-counterexample.md).** The even-first rule missed 6 of 14 pairs, and the counts-only alternative missed 4. Two new descriptions using PES groups fit the observations, but both leave eight possible missing-bit triples on our AD102. The [4090 signatures](research/ga106-counterexample.md#a-prospective-test-on-ad102) show how another observation could distinguish them.

The earlier rule [matched all 105 pairs on an RTX 3090 and an RTX 4090](research/tpc-rank.md). Their short groups all lacked bit 0. Those matches still reproduce. Physical GPC assignment on our card remains unresolved.

## Could 68 SMs identify a yellow OFF recovery?

[Two 2689 comparisons show exactly the same GR change at different STATUS slots](research/gr-ids.md). Both gain one count at dense row 2. The register arrays locate the changes at GPC8.TPC0 and GPC6.TPC0, both previously marked RECONF. Across 96 rows, a direct reading of either low MYINDEX/GPCID byte as a STATUS slot fails 55 times.

[Three AD102 field records rule out a shared fixed GR slot order](research/gr-followup.md). Slots 2 and 4 remain active in two reports, but the recorded counts force opposite orders. The expanded Rust test reproduces all 16 positional warnings across seven external records and a local control.

[Hopper provides a counterexample to a cross-architecture sorting assumption](research/gr-gh100.md). Three complete GH100 observations place the two largest groups at opposite ends. A [test-only H200 patch](patches/ssdiag-gh100-pair.patch) reproduces two positional warnings while the totals agree.

**Counts alone leave six possible cases here.** Two independent public diagnostics on GA102 and AD103 produced five positional warnings even though the counts agree after sorting. We reproduced these warnings with the original Rust analysis function. For the two archived AD102 layouts, either OPT position and the RECONF position all predict the same counts under an increasing-count model. [Evidence and six simulations](research/gr-order.md) · [Candidate diagnostic patch and tests](patches/gr-order-draft.md)

## Direct affinity observations on one AD102

**All 33 logical TPCs now have a measured affinity label and a pair of scheduled SM IDs.** The six labels from `SR_AFFINITY` agree with all 24 timing measurements. A separate run matched all 33 triples again in one process using CUPTI and the same CUDA stream per allocation. These labels describe visible units. Both historical physical masks remain compatible with the measured counts.

在本机直接读到六个亲和性值，和时钟分组、CUPTI 分配、逐组实际执行三方面一致。仍为 66 个 SM，尚无黄色 OPT 恢复证据。

[Report / 实验报告](research/affinity.md) · [Interactive HTML / 交互图](research/affinity.html) · [Lane-level replay](experiments/affinity.json) · [Single-process check](experiments/affinity-bound.json)

## Six groups measured from independent SM clock samples

**24 of 24 launches returned the same six groups** on this AD102. A timing-only reconstruction found three sets of 10 SMs and three sets of 12. We then joined those sets to the previously recorded CUPTI labels. In ascending logical TPC order the group lengths are **5, 5, 5, 6, 6, 6**. The comparison `(SM ID // 2) % 6` correctly predicted group membership for all 2,145 unordered pairs of SM IDs. The timing observations leave the physical GPC numbers unknown.

[Clock measurement and interpretation](research/clock-groups.md) · [Relative timing intervals](experiments/clock-groups.json) · [Offline Python replay](tools/replay_clocks.py)

## Do the individual SM pairs return correct results?

Every one of the **66 scheduled SM IDs** appeared in each of two mixed arithmetic tests. Both CPU reconstructions matched all 10,813,440 output bytes per run. Each run checked 1,081,344 matrix values, 270,336 FP32 values and 540,672 FP16 components. In the second test, every value could distinguish the reference from a specified rounding alternative. All 1,892,352 agreed with the reference. [Method and limitations](research/partition-math.md) · [Integer vectors](experiments/partition-math.json) · [Precision vectors](experiments/partition-precision.json)

## Which SMs ran work on each logical TPC?

**We measured the mapping on a 66 SM AD102.** Logical TPC 0 ran work on SMs 30 and 31. Logical TPC 15 ran work on SMs 0 and 1. On this board, integer division of the SM ID by two gives the wrong CUPTI logical TPC for **32 of 33 pairs**. Forward and reverse single-resource runs and an independent six-group reconstruction agreed for all 33 pairs. The untraced control reproduced the partition-to-SM pairing. These logical labels cannot select the physical GPC mask.

[中文与英文实验报告 / Measurement report](research/green-contexts.md) · [Interactive pair map](research/logical-pairs.html) · [First sweep](experiments/green-map.json) · [Second sweep](experiments/green-repeat.json) · [Empirical ordering model](research/logical-order.md)

## What actually changed?

| Paired evidence | TPC count by STATUS | Previously OPT-marked positions that became active | Previously RECONF-marked positions that became active |
|---|---:|---:|---:|
| [T · TU106, published excerpt](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/tu106-1f11-windows-tpc-1225/README.md#L22-L36) | 15 → 18 | 3 of 3 | Not reported |
| [A · AD102, five planes](experiments/community-a.json) | 33 → 34 | 0 of 2 | 1 of 1 at GPC8.TPC0 |
| [C · AD102, seven planes](references/community/c-paired.json) | 33 → 34 | 0 of 2 | 1 of 1 at GPC6.TPC0 |

These are positions in three third-party records. They do not measure the success rate of an OPT-targeted intervention. A has no paired CUDA test. C reports 66 → 68 through a CUDA attribute. Neither demonstrates that a formerly OPT-marked TPC ran correct workloads. [The comparator](tools/paired_status.py) records observed STATUS changes before checking any model. Its tests include a synthetic change in STATUS while OPT stays set.

[Earlier diagnostic A0](research/extra-pair.md) agrees on the 60 available fields with the in-experiment precheck A1. Its extra fields remain separate. In [the two-GPU report C](research/c-identity.md), CUDA and the management tool list the boards in opposite orders. Matching by bus location and device type preserves the 66 → 68 attribute change with the other device at 36 → 36.

**What the physical positions tell us.** Across 12 pre-state records grouped into seven masks, the first two enabled GPCs in ascending physical order each have an individual disable at TPC0. The third has a RECONF marker at TPC0. Three layouts have gaps between those GPC numbers. This pattern was identified retrospectively. The sources overlap, several use shared decoding logic, and the ordering is an analytical convention. [Source locations and qualifications](research/layouts.md)

**What the chain comparison tells us.** For four published M records, all 576 decoded DISABLE and RECONFIG bits agree between representations. Half lie in entirely disabled groups. The active rows contain eight DISABLE bits and four RECONFIG bits. Finding both kinds in the decoded record weakens a driver-only explanation for these examples. It leaves open when, how, or whether each setting can change. [Bit counts and disagreements](experiments/chain.json) · [Independent replay](tools/check_chain.py)

**Can those positions identify a unique hardware order?** Even assuming one fixed priority list across all cards, [864 possible lists](research/order-model.md) reproduce all seven observations. Only four masks can be uniquely predicted after withholding every record of that mask. We provide an [independent enumeration](tests/test_order_enumeration.py) and a way to compare proposed orders on unseen examples.

## Reproduce without a GPU

Use Python 3.11 or later. The evidence replay below uses only the standard library. Run from the repository root.

```sh
python -B tools/replay.py
python -B tools/order_model.py --mask 0xfc0
```

The extended tests use NumPy. The Windows adapter-binding tests run only on Windows. Rebuilding the exact wording patch also requires the optional upstream source snapshot.

```sh
python -m pip install numpy
python -B tools/replay_matrix.py
python -B tools/replay_partition_math.py --compare experiments/green-map.json --compare experiments/green-repeat.json
python -B tools/replay_partition_math.py --file experiments/partition-precision.json
python -B -m unittest discover -s tests
```

The NumPy replay rebuilds matrix products from **17 distinct inputs over 23 launches** with an independent int64 reference. It checks [46 recorded output digests](experiments/matrix-digests.json) against the reconstructed little-endian FP32 results. The archived SM coverage and lane index checks remain reported observations. A numerical replay cannot authenticate original hardware. Public snapshots omit raw host inventories, GPU UUIDs, user paths and original screenshots. Download the repository to view HTML reports locally.

The `--mask` example treats 0xfc0 as a hypothetical six-disabled GPC mask. It reads local JSON only and compares the 13 distinct predicted layouts. No actual card with that mask is assumed.

## Optional local measurements on Windows

The following commands use an explicitly selected AD102 2689 device. Supply your own PCI address in place of BDF. Keep the generated local captures private. In particular, full XML inventories may contain process names and unique identifiers.

- With a supported NVIDIA driver and NumPy, run `python benchmarks/repeatability.py BDF` for [13 short, isolated matrix checks](benchmarks/repeatability.md). This protocol expects 8,448 cores, 66 SMs and compute capability 8.9. The archived run used the [original single-address build](https://github.com/JOHNWICKI117/AD102-OPT-Recovery/tree/bc4a1fc108110c4baf7fed5bf05a02abacf88088). The later CLI accepts the selected address explicitly in each worker.
- To compare user-mode API counts, install MSVC and the Windows SDK, then use `python tools/prepare_graphics.py --fetch` for the pinned headers and app-local runtime. Next run `python tools/consensus.py --collect BDF`. This builds the two graphics probes. Full local results are written beneath `dumps/`. There is no physical GPC readback in these API queries.

## Research and contributions

- [Scope of Windows public APIs](research/api-coverage.md) · [Vulkan, DXGI and CUDA result](experiments/consensus-v2.json) · [GR count ambiguity](research/gr-evidence.md)
- [Upstream history](research/source-history.md) · [GSP inventory](research/gsp.md) · [Community evidence](research/community-github.md) · [Search for counterexamples](research/holdout.md)
- [Diagnostic text patch](patches/ssdiag-def-counts.patch) and [rationale](patches/pr-draft.md). It distinguishes 36 physical slots in disabled rows from 34 after two DEF-marked positions are counted separately. No changes to hardware operations.
- [How to contribute a redacted observation](CONTRIBUTING.md) · [Attribution](NOTICE.md) · [GPL-2.0-only](LICENSE)

The project is independent of NVIDIA and the cited repositories. AI assistance was used for code, analysis and translation.
