# AD102 topology and CUDA evidence

**No verified yellow OPT recovery.** The measured RTX 4070 Ti SUPER exposes **66 SMs and 8,448 cores**. This repository separates the physical positions in archived observations from the compute units that ran work on the measured card. It includes offline analysis, a diagnostic wording patch, and user-mode CUDA tests. There is no device unlocker in this repository.

[中文研究摘要](research/round2.md) · [Raw status comparisons](experiments/status-transitions.json) · [Seven layouts](research/layouts.md) · [Source provenance](research/provenance-review.md) · [CUDA results](benchmarks/README.md)

[Explore the offline HTML comparison](research/evidence.html) · [13 intermittent matrix checks](benchmarks/repeatability.md)

## What actually changed?

| Paired evidence | TPC count by STATUS | Previously OPT-marked positions that became active | Previously RECONF-marked positions that became active |
|---|---:|---:|---:|
| [T · TU106, published excerpt](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/tu106-1f11-windows-tpc-1225/README.md#L22-L36) | 15 → 18 | 3 of 3 | Not reported |
| [A · AD102, five planes](experiments/community-a.json) | 33 → 34 | 0 of 2 | 1 of 1 at GPC8.TPC0 |
| [C · AD102, seven planes](references/community/c-paired.json) | 33 → 34 | 0 of 2 | 1 of 1 at GPC6.TPC0 |

These are positions in three third-party records. They do not measure the success rate of an OPT-targeted intervention. A has no paired CUDA test. C reports 66 → 68 through a CUDA attribute. Neither demonstrates that a formerly OPT-marked TPC ran correct workloads. [The comparator](tools/paired_status.py) records observed STATUS changes before checking any model. Its tests include a synthetic change in STATUS while OPT stays set.

**What the physical positions tell us.** Across 12 pre-state records grouped into seven masks, the first two enabled GPCs in ascending physical order each have an individual disable at TPC0. The third has a RECONF marker at TPC0. Three layouts have gaps between those GPC numbers. This pattern was identified retrospectively. The sources overlap, several use shared decoding logic, and the ordering is an analytical convention. [Source locations and qualifications](research/layouts.md)

**What the chain comparison tells us.** For four published M records, all 576 decoded DISABLE and RECONFIG bits agree between representations. Half lie in entirely disabled groups. The active rows contain eight DISABLE bits and four RECONFIG bits. Finding both kinds in the decoded record weakens a driver-only explanation for these examples. It leaves open when, how, or whether each setting can change. [Bit counts and disagreements](experiments/chain.json) · [Independent replay](tools/check_chain.py)

## Reproduce without a GPU

Use Python 3.11 or later. The evidence replay below uses only the standard library. Run from the repository root.

```sh
python -B tools/replay.py
```

The extended tests use NumPy. The Windows adapter-binding tests run only on Windows. Rebuilding the exact wording patch also requires the optional upstream source snapshot.

```sh
python -m pip install numpy
python -B -m unittest discover -s tests
```

The replay recomputes published numerical evidence. It cannot authenticate original hardware or rerun a historical measurement. All public snapshots omit raw host inventories, GPU UUIDs, user paths and original screenshots. Download the repository to view HTML reports locally.

## Research and contributions

- [Scope of Windows public APIs](research/api-coverage.md) · [Vulkan, DXGI and CUDA result](experiments/consensus-v2.json) · [GR count ambiguity](research/gr-evidence.md)
- [Upstream history](research/source-history.md) · [GSP inventory](research/gsp.md) · [Community evidence](research/community-github.md) · [Search for counterexamples](research/holdout.md)
- [Diagnostic text patch](patches/ssdiag-def-counts.patch) and [rationale](patches/pr-draft.md). It distinguishes 36 physical slots in disabled rows from 34 after two DEF-marked positions are counted separately. No changes to hardware operations.
- [How to contribute a redacted observation](CONTRIBUTING.md) · [Attribution](NOTICE.md) · [GPL-2.0-only](LICENSE)

The project is independent of NVIDIA and the cited repositories. AI assistance was used for code, analysis and translation.
