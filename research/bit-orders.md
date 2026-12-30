# Two local ranks can separate four AD102 ordering models

**Follow-up.** [Inverting the visit order](pes-inverse.md) adds a conditional test. If both short rows have PES sizes 2,1,2, the lower-first scoring rule excludes local rank 2 from their first two visits.

**中文摘要**　放宽“启用位按物理序号递增得到局部编号”后，穷举 518,400 对顺序，恰有两种固定位序能配合按组轮转，重现六份公开表的全部 172 对。它们与原有两个 PES 模型在一份 4090 布局上给出四种不同预测。即使不知道两条短组各自的物理编号，只要同源全局表中第 20、21 项的局部 TPC 编号即可四分。该布局还没有对应的排序实测。不能据此确定本机物理缺位或宣称黄色 OPT 恢复。

## The specific comparison

For the [RTX 4090 report with short masks 0x37 and 0x3b](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8156510705), let `q` be the global logical TPC ID and `k` the local logical TPC ID within its group. These are zero-based IDs from a matching SM-order table. For a pair of SM rows sharing `q`, the two `k` values must agree. Neither a CUPTI mask bit nor a block index supplies this coordinate.

**Conditional prediction.** Sort the two values of `k` at `q=20` and `q=21`. Assuming the layout and interleaving below, each outcome has a different interpretation.

| Unordered local ranks | Compatible model | Visits in the 0x37 row | Visits in the 0x3b row |
|---|---|---|---|
| 2, 3 | Fixed 1 | 03124 | 02314 |
| 1, 2 | Fixed 2 | 01324 | 02314 |
| 2, 2 | PES rotate | 02314 | 02314 |
| 3, 3 | PES longest first | 03214 | 03214 |
| Anything else | All four contradicted under these assumptions | — | — |

The [profile](../references/community/gr-ids.json) has two five-member rows and nine six-member rows. Assume that the increasing count order is the logical group order. Starting with the first long row and rotating visits groups 2 through 10, then 0 and 1. Longest first gives the same interleaving. The first two short-row visits occur at 9 and 10, their second visits at **20 and 21**. The two short masks can exchange logical groups. The table uses unordered ranks to remove this ambiguity.

Testing each single position and every two-position choice in the 64-entry sequence, only **{20,21}** separates all four families under either assignment of the two masks. Positions constant across candidates can be dropped before the search. The [other 4090 report](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/370#issuecomment-8174393917) with 0x3e and 0x3b can separate longest first from the rest. The [two 0x3e report](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8159115112) cannot distinguish the four even with a full order table.

These are predictions for existing mask records. We have no corresponding SM order for those observations. An unexpected group order invalidates the fixed-position shortcut. Where a complete table is available, compare every entry. The [virtual-rank SCG model](scg-order.md) coincides with longest first at all 64 positions for both assignments of the short rows in these profiles. Even the complete table cannot distinguish those two explanations here.

## Why two more models survived

The [GA106 result](ga106-counterexample.md) ruled out a fixed physical visit order **combined with ascending local numbering**. Keep a fixed visit order but allow local numbering to vary from ascending. Define two permutations of the six bit positions, shared across reports.

1. Filter **L** to the enabled bits of a row. Their positions in this filtered list are their local ranks `k`.
2. Filter **U** to the same enabled bits. Visit them in that order, reporting the ranks assigned in step 1.
3. Interleave the resulting per-group sequences using the same outer rotation or longest-first policy as in the two prior PES models.

The 172 observed pairs across six [archived reports](pes-index.md) contain six distinct masks. Rows sharing a mask agree on their local visit sequence. A full six-bit row visits ranks 024135, so selecting L determines U uniquely. The [solver](../tools/bit_orders.py) tests 720 choices of L. A [separate test](../tests/test_bit_orders.py) directly enumerates all 720 × 720 possibilities and finds the same two solutions.

| Model | L | U | Errors among 172 (group, local rank) pairs |
|---|---|---|---:|
| Fixed 1 | 013245 | 034125 | 0 |
| Fixed 2 | 031245 | 014325 | 0 |

On GA106 both solutions place physical bit 2 at local rank 3 of a full five-bit row. Delete rank 3 from 02413, then decrement surviving ranks above 3. The result is **0231**, matching the recorded short row. Ascending numbering would instead delete rank 2 and produce 0312. An implementation in another driver [does rank enabled bits in ascending order](pes-index.md#what-constrains-a-physical-bit). The two solutions here are counterexamples to uniqueness from coordinates alone. No hardware evidence establishes either L.

The interleaving assumption matters. Scanning each bit of U across all groups before moving to the next bit gives 12 errors in 14 positions on GA106 for either solution. The first bit is present even in the short group, so that scan begins at group 0. The archived sequence begins at group 1.

## Additional constraints and the remaining gap

The four archives with a virtual TPC field supply 67 pair values. A single fixed priority for both physical visitation and virtual numbering cannot explain them. In the AD104 full group the virtual sequence is 012345. Removing a member from a common ordering would preserve relative order, yet the short group reads 12034.

A different hypothesis generates virtual ranks by visiting PESs in increasing order, taking one member from each per round. Which member comes first within a PES matters. Using the [recorded position-to-PES labels](../references/community/pes-order.json), the errors by observed pair identity are as follows.

| Assumed PES member order for the virtual field | Fixed 1 | Fixed 2 |
|---|---:|---:|
| Ascending local rank k | 0/67 | 30/67 |
| Ascending physical bit | 28/67 | 44/67 |

If local-rank ordering within each PES is independently established, Fixed 2 falls away. The third visit in a known 0x37 row would distinguish Fixed 1, rotate and longest first with values 1, 3 and 2. Without that extra assumption, a single visit cannot separate all four. Across all 63 nonempty six-bit masks only **0x1d and 0x37** have four distinct full signatures. Each needs two visits for four-way separation when the row is identified.

For our own [66-SM software proxy](tpc-rank.md), the three short rows have sequence 13024. Both fixed models permit only bit 0 missing in each such row. Both PES models permit bit 0 or 1. All four therefore accommodate a bit-0 gap. The software data cannot choose between them or identify the physical slots. No board state changed.

## Reproduce

    python -B tools/bit_orders.py --check
    python -B -m unittest discover -s tests -p "test_bit_orders.py"
    python -B tools/bit_orders.py --ranks 2 3

The last command is a synthetic example of the two-position classifier for the 0x37 plus 0x3b layout. It makes no hardware query. A match identifies one family within this finite comparison. Other rules can also fit the data.
