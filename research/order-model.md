# How much of the GPC order can seven masks identify?

**864 orders fit the same observations.** Ascending physical GPC number is a simple description of all [seven observed masks](layouts.md). Even if every card shares one fixed ordering, those records cannot identify that order uniquely.

[Computed results](../experiments/order-model.json) · [Solver](../tools/order_model.py) · [Checks on smaller full enumerations](../tests/test_order_model.py)

## Hypothesis and deductions

For this calculation only, suppose an underlying order lists all 12 GPCs once. Remove the six disabled groups from this list for each pre-state. The first two remaining groups are assigned the observed pair of individual DISABLE positions, in either order. The third gets the RECONFIG position. All three are at TPC0. This is a conditional model for comparing data. It makes no claim about a physical address, manufacturing decision, initialization code or operation of a GPU.

Each observation forces five comparisons. Both DISABLE groups must precede the RECONFIG group, and that group must precede each of the other three active groups. Combine the constraints across the seven masks and retain all implied comparisons, even those that pass through an inactive group on another card. The resulting partial order fixes **46 of the 66 unordered pairs**. Counting its linear extensions gives **864** of the 12! possible total orders. We assign no probability to an order or mask.

GPC0 is disabled in every one of the seven observations. It can occupy any of twelve positions in the hypothetical list. Removing that source of ambiguity still leaves 72 orders of the other eleven groups. An [independent enumeration](../tests/test_order_enumeration.py) filters complete orderings by checking prefixes against the original physical pairs. Its projections agree with the solver on every six-active subset and on every withheld mask.

## Leave an entire mask out

Train on the other six masks and count the distinct predictions for the missing mask. All records sharing that mask are withheld together. The two DISABLE groups are always treated as an unordered pair. This assesses redundancy within the data used to develop the hypothesis. It gives no independent estimate of accuracy on new boards.

| Held-out disable mask | Distinct predictions for the three positions | Observed included |
|---|---:|---|
| 0x03f | 1 | yes |
| 0x05f | 1 | yes |
| 0x21f | 1 | yes |
| 0x81f | 1 | yes |
| 0x90f | 2 | yes |
| 0x837 | 3 | yes |
| 0x3c9 | 14 | yes |

The H layout is implied by the other six masks under these assumptions. Its agreement adds no evidence that ascending order is uniquely correct. M2 (0x3c9) is more informative within this family.

## Which existing records would help?

Of 924 six-active subsets, 917 have yet to appear in the table. All 864 orders agree on the positions for 229 of those unseen masks. They disagree on the other **688**. These are combinatorial subsets. Their availability as manufactured cards is unknown.

* For **0xf09**, every surviving order predicts DISABLE at GPC1 and 2 and RECONFIG at GPC4. A different, well-sourced position would challenge the entire fixed-order family.
* For **0xfc0**, 13 signatures remain compatible. Ascending order picks GPC0 and 1 for DISABLE and GPC2 for RECONFIG. An observation of a different compatible signature could distinguish ascending order from alternatives.
* A nonzero individual TPC index is a direct counterexample to the TPC0 condition. Neither the comparator nor the model should relabel such a position.

Both examples are hypothetical. The following commands operate on files already in the repository.

```sh
python -B tools/order_model.py --check
python -B tools/order_model.py --mask 0xfc0
```

## 中文摘要

七种整组禁用掩码都符合“活动组按物理号升序排列后，前两组的 TPC0 单独禁用，第三组的 TPC0 重配置”。这个规则能描述现有材料。假设所有样本共用一个固定顺序，七种掩码只能确定 66 对先后关系中的 46 对，仍有 **864 种**顺序与全部样本相容。每次拿掉一种掩码及其所有重复记录，七次中有四次可以唯一推出缺失的三处位置，其中包括 H 的 0x21f。

对于其余 917 种数学上可列举的掩码，有 229 种得到一致预测，688 种产生分歧。0xf09 和 0xfc0 是两个适合寻找已有资料的例子。前者适合反驳整个固定顺序假设，后者可区分最多 13 种位置组合。没有证据说明这两种掩码一定有对应实物。以上计算无法从 66 SM 反推出本机的物理坐标。
