# How much evidence would identify a new TPC?

**中文摘要**　已知一行由 5 个 TPC 变为 6 个，若同组按物理位升序，刻意追踪三条跨阶段身份就够，但任意追踪 22 条仍可能有两解。放弃组内排序后，已知增长组必须追踪该组的 5 个旧成员，未知增长组时自适应最坏需要 7 条。这里的身份要求独立确认同一物理成员跨阶段存续。相同的 SM 编号、CTA 位置、亲和性或 CUPTI 标签均不足以提供这一点。

The [A and C comparisons](ad103-order.md) each show one additional active TPC in STATUS and GR counts. Both lack a paired execution table. The following is an identifiability calculation, conditional on those shapes. It assumes six groups persist, no other member changes, and the two stage-specific groupings are observed. It does not establish that a disabled unit can run.

An **anchor** is independent evidence that a specific old TPC at position `q` survived at a particular new position `q'`. A stage-specific software number alone cannot establish identity across stages. Even a fully reproduced [CTA assignment pattern](cta-order.md) can be identical under several physical renamings.

## If ascending bit rank holds

Use group offsets `r = q % 6` and `d = q' % 6`, indexed by first appearance in the predicted cycle. Old sizes are 6, 6, 6, 5, 5, 5 and new sizes are 6, 6, 6, 6, 5, 5. These are cycle offsets, not the numeric GR rows. Three choices of growing group, 24 assignments to the four new full groups and two assignments to the remaining short groups give **144 distinct mappings**. Each occurs 12 times in the 1,728 slot assignments of each board.

Under the ascending-bit hypothesis the added bit 0 takes its group's first turn. Each old member in that group shifts one round later. Others retain their round. If the group grows, then `q' // 6 = q // 6 + 1`. Otherwise the round must stay the same. A short-to-full anchor identifies the new position as `d` and provides an immediate round consistency check.

| Number of old groups sampled | Group subsets | Subsets guaranteeing a unique new position |
|---:|---:|---:|
| 0 | 1 | 0 |
| 1 | 6 | 0 |
| 2 | 15 | 0 |
| 3 | 20 | 2 |
| 4 | 15 | 6 |
| 5 | 6 | 6 |
| 6 | 1 | 1 |

Three deliberately chosen anchors guarantee identification. Take one member from each old full group to exclude three possible new offsets, or take one from each old short group to find the growth directly. Within a group every member has the same shift, so more anchors from that group add no information under this hypothesis.

**A concrete ambiguity with 22 anchors.** Take all members whose old residue is 0, 1, 3 or 4. Each maps to `q + 1`. Old groups 2 and 5 can still exchange their destinations, leaving the new TPC at 0 or 3. These four groups hold 22 members in total. Exhausting all 64 group subsets proves that no larger ambiguous subset exists. Any 23 distinct old members therefore suffice, assuming consistent observations.

## Without a within-group order

Keep the stage-specific groups and allow every internal permutation. If the growing group is known, its six new positions contain five survivors. Tracking `k` of them still leaves `6 − k` possible positions for the extra member. All five are necessary in this observation model. The code checks all 720 orderings.

If the growing group is unknown, query one old short group at a time. A surviving member landing in a new short group rules out that old group. In the worst case two probes miss and the growing group then needs five distinct survivors, giving **7** adaptive probes. A fixed plan must cover all five members of each of the three candidate rows, giving **15** anchors. A direct observation tying the new TPC itself to a physical bit and execution position would bypass this survivor-only problem.

## Reproduce

    python -B tools/pair_anchors.py --check
    python -B -m unittest discover -s tests -p "test_pair_anchors.py"

[The enumerator](../tools/pair_anchors.py) uses only the two group profiles. [The tests](../tests/test_pair_anchors.py) independently project all physical assignments derived from A and C, including multiplicities, and check every possible one-member extension of the 22-member example. The numbers count possibilities, without a probability model.
