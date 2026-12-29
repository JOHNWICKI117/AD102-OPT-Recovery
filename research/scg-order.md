# A four-label test for the order of TPCs across GPCs

**Follow-up.** [A 33-TPC AD103 observation](ad103-order.md) matches the local AD102 software coordinates at 33 representative positions. The two 38-TPC profiles below still need matching observations.

**The published SCG score puts every GA106 pair in the right GPC. Scanning by increasing local TPC ID still gets 9 of 14 pair positions wrong.** All three groups violate a necessary condition for that scan. Changing the PES assignments alone cannot fix it.

Using a virtual index to break ties fits the six available tables, as do the two [earlier queue models](ga106-counterexample.md). We found a way to separate their predictions using just four group labels. The test needs a matching AD103 table, which we do not have. This is an offline comparison of numbering rules. It supplies no additional working SM or change in STATUS.

## What the source actually establishes

Linux v6.15 has a [Nouveau scoring function and TPC selection loop](https://github.com/torvalds/linux/blob/v6.15/drivers/gpu/drm/nouveau/nvkm/engine/gr/gv100.c#L105-L270). The [TU102](https://github.com/torvalds/linux/blob/v6.15/drivers/gpu/drm/nouveau/nvkm/engine/gr/tu102.c#L96-L102) and [GA102](https://github.com/torvalds/linux/blob/v6.15/drivers/gpu/drm/nouveau/nvkm/engine/gr/ga102.c#L147-L154) tables reference it. Both constructors have a separate GSP branch ([TU102](https://github.com/torvalds/linux/blob/v6.15/drivers/gpu/drm/nouveau/nvkm/engine/gr/tu102.c#L218-L225), [GA102](https://github.com/torvalds/linux/blob/v6.15/drivers/gpu/drm/nouveau/nvkm/engine/gr/ga102.c#L351-L358)). The [AD102 constructor](https://github.com/torvalds/linux/blob/v6.15/drivers/gpu/drm/nouveau/nvkm/engine/gr/ad102.c#L28-L46) requires the [separate GSP path](https://github.com/torvalds/linux/blob/v6.15/drivers/gpu/drm/nouveau/nvkm/engine/gr/r535.c#L475-L506). These references do not establish an Ada firmware implementation.

Nouveau keeps the first maximum. The [nvgpu implementation](https://github.com/OE4T/linux-nvgpu/blob/21d928824dc7ca3dc17603a53b11edc6641ace2d/drivers/gpu/nvgpu/hal/gr/config/gr_config_gv100_fusa.c#L282-L319) keeps the last. Its [ordinary SM table](https://github.com/OE4T/linux-nvgpu/blob/21d928824dc7ca3dc17603a53b11edc6641ace2d/drivers/gpu/nvgpu/hal/gr/config/gr_config_gv100_fusa.c#L364-L395) expands TPCs into adjacent SM entries. Nouveau lists one entry per TPC in this function. We compare only the TPC order.

### Coordinate assumptions

* Each observation is a sequence of (g, k) pairs indexed by zero-based global TPC ID q. Here g is the logical GPC, k is localTpcId. The relevant fields are separate in the [580 structure](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/b81d58ee0224d1d290bef1c080592b619e184042/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080internal.h#L224-L245).
* We use the position-to-PES map **before** compressing active positions into increasing ranks k within each group. This is a model assumption. A sparse six-bit STATUS complement cannot simply be passed to a loop bounded by five active members. Nouveau also contains an explicit [PES-based conversion of local indices](https://github.com/torvalds/linux/blob/v6.15/drivers/gpu/drm/nouveau/nvkm/engine/gr/gv100.c#L88-L103).
* For the virtual variant, visit the first active member of each PES in label order, then the second of each, skipping absent entries. These local ranks agree with the [67 available virtual values](ga106-counterexample.md) by pair identity. The two 575 tables lack this field. NVIDIA's [US20230288471A1, Tables I and II and discussion of Figure 23](https://patents.google.com/patent/US20230288471A1/en) describes examples of numbering across PESs. Using such numbers to break SCG ties is our hypothesis.

## Numerical replay

At each step consider each remaining TPC as the next item in an offline list. Score what would remain after taking it. Use three integers ordered by decreasing significance. All divisions below discard the fraction.

1. The minimum over GPCs of 512 times the remaining count divided by that GPC's starting count.
2. 512 times the number of still represented PESs divided by the initial number. PES labels are local to their GPC.
3. For remaining counts r, compute the integer mean of 512r. Take the integer mean absolute distance from that mean, divide by the largest r, and subtract the quotient from 512.

An empty remainder scores zero. Each field fits ten bits. The [tests](../tests/test_scg_order.py) compare tuple ordering with a separate packed-integer calculation that recounts every candidate set. The final choice in each step takes the largest score. **First** breaks ties by the lowest (g, k), **last** by the highest (g, k), and **virtual** by the lowest (g, virtual rank). The virtual variant derives its ranks from masks and PES labels alone.

| Existing observation | TPC pairs | First errors | Last errors | Virtual errors |
|---|---:|---:|---:|---:|
| AD104 | 23 | 0 | 23 | 0 |
| GA104 | 19 | 0 | 19 | 0 |
| TU116 | 11 | 0 | 11 | 0 |
| GA102 | 41 | 0 | 41 | 0 |
| AD102 | 64 | 0 | 64 | 0 |
| GA106 | 14 | 9 | 14 | 0 |
| **External total** | **172** | **9** | **172** | **0** |
| [Local AD102 proxy](tpc-rank.md) | 33 | 0 | 33 | 0 |

All scores reuse the [six published observations](ga106-counterexample.md#reproduce-and-check-provenance). These comparisons are retrospective. In the local row we use affinity and CUPTI ranks, three assumed 0x3e masks, three full masks and a borrowed six-position map. That row is not an independent physical mapping. The 64-pair external AD102 example has a score tie on 63 steps under the first policy.

### A necessary last entry, independent of the PES assignment

Fix a GPC. Its candidates have identical first and third fields at any given step. While any PES in it has two or more remaining members, selecting a member there preserves one more PES than selecting a singleton. This strictly improves the second field with at most 36 PESs here. Within one PES, ties always go to the smaller k under the first policy. Consequently the largest k survives to the singleton stage. It is then taken last in its GPC. Steps in other groups cannot reverse either comparison. The reverse scan saves the smallest k for last.

GA106 ends with **1 instead of 3** in the four-member group and **3 instead of 4** in each five-member group. The first scan misses every q from 5 through 13, entirely within the correct groups. The terminal contradiction holds for any partition of these ranks into PESs, provided the scanned indices equal the reported k and every TPC is in exactly one PES. The test suite also checks all 1,092 assignments to three labels for group sizes one through six. The result challenges the ID assumption and scoring rule together.

Using virtual rank as a tie breaker does **not** mean sorting the entire table by increasing virtual ID. The recorded virtual value drops from 2 to 0 at q=11 on AD104 and from 1 to 0 at q=9 on GA104 and q=5 on TU116. A global ascending sort fails regardless of its tie policy.

### Why a 4090 short group is insufficient

For PESs with at most two active members, the virtual scan first takes one from each doubleton in label order. Among the remaining singleton PESs, original singletons come before second members of doubletons. This gives exactly the earlier longest-first **within-group** ordering. Tests cover all 63 nonempty six-bit masks.

With [4090 short masks 0x37 or 0x3b](ga106-counterexample.md#a-prospective-test-on-ad102) the local predictions are 02314 for rotate, 03214 for both longest-first and virtual SCG, 03124 for first and 41320 for last. The earlier test can still distinguish rotate from longest-first. We found no paired global SM table in the two source reports for the discriminating masks.

## Prospective test on two AD103 profiles

The [existing records](../references/community/gr-ids.json) have 38 TPCs each. Assume GR row order is logical g order. The width-four slot contributes only its low four positions. The two five-count groups of profile P may exchange masks without changing these group predictions. The tests check both assignments. We use the six-position map from the AD102 example, restricted to valid positions.

| Profile | Reported GR counts | Assumed active masks in that order |
|---|---|---|
| [P](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8160966353) | 4 5 5 6 6 6 6 | 0f 3e 3b 3f 3f 3f 3f |
| [Q](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8163994795) | 3 5 6 6 6 6 6 | 0b 3e 3f 3f 3f 3f 3f |

Take the four GPC labels at **q = 6, 26, 27, 33**, in that order. Replace the first new label by A, the next new one by B, and so on. For example 21, 9, 21, 21 gives ABAA. No physical GPC numbers are required.

| Conditional outer order | P | Q |
|---|---|---|
| Rotate | ABAA | AABB |
| Longest first | ABAB | ABCC |
| SCG first or virtual | ABCB | AABA |
| SCG last, negative control | ABCD | AABC |

The signatures distinguish all eight profile and outer-order combinations in the table. Three positions have just five possible equality patterns, so four are necessary for a single test distinguishing even the six primary combinations. Of all 73,815 four-position subsets, 14 separate the six primary combinations and five separate all eight. Two independent enumerations agree.

These are **predictions**. A match only selects among the listed cases. It does not distinguish the two increasing SCG scans, establish a local PES mapping, or validate another card's numbering. Check profile and provenance separately. Use the complete 38-label comparison when available. A different observation can reject all listed cases. A software grouping would first need independent support for its relation to q and g.

## Reproduce

```text
python -B tools/scg_order.py --check
python -B -m unittest discover -s tests -p test_scg_order.py
python -B tools/scg_order.py --labels 21 9 21 21
```

The final example is synthetic. The [offline program](../tools/scg_order.py) accepts either the four probe labels in the indicated order or all 38 labels from q=0 through 37. In the full mode it compares all positions up to a bijective relabeling.

## 中文摘要

GA106 的三组都违反了局部编号升序打破同分时的末项约束。即使重分 PES，也无法在这套假设下补救。按虚拟序号打破同分能拟合已有 172 对外部记录，但样本已用于建模。两个 4090 掩码仍无法把该规则和最长优先的组内排序分开。

公开的两种 AD103 布局提供了新的交叉检验。只需知道全局 TPC 序号 6、26、27、33 对应的四个组标签是否相同，就能在表内区分两种布局和三种组间排序，还能分辨反向对照。尚未得到与这两份布局同源的 SM 表。没有新增的实机拓扑变化或开核结果。
