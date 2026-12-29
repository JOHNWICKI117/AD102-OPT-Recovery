# 逻辑 TPC 位与 SM 对顺序 / Logical TPC bits and SM pairs

**同板事后分析，尚待外部盲测。** 按逻辑位 `b` 升序，将每组相邻偶、奇 SM 编号压成 `q = floor(smid / 2)`。33 组中有 32 组不满足 `q = b`。下文所有编号只描述软件观测顺序。

**Post hoc, single board.** Sort the 33 pairs by logical TPC bit `b`. Each adjacent even/odd pair shares a quotient `q = floor(smid / 2)`. Only one pair satisfies `q = b`. These are software observations. Physical coordinates remain unknown.

## 分段与对照 / Segments and controls

工具只从 [green-map.json](../experiments/green-map.json) 的 `summary.rows` 使用 `logical_tpc`、`sm_ids`。对每个模数 `m = 1…33`，先按 `q mod m` 盲取极大等值连续段，再核对预设的六段模型。六个长度均在 1 到 6 之间且总和为 33，穷举得到 56 个有序向量。令 `g` 为从零起算的段序号，`a` 为首项余数。判据为每项满足 `q mod m = (g + a) mod m`。

The scan infers maximal constant-residue runs from the two CUDA fields alone. It then tests all 56 ordered length vectors under a six-segment model with lengths 1–6 and sum 33. The table counts vectors with zero errors over all pairs, first fixing `a = 0`, then allowing a constant translation. Moduli above 33 cannot change the observed residues.

| m | 余数段 / Run residues | a = 0 | 自由起相 / Free a |
|---|---|---:|---:|
| 1 | 0 | 56 | 56 |
| 2 | 1,0,1,0,1,0 | 0 | 1 |
| 3 | 0,1,2,0,1,2 | 1 | 1 |
| 6 | 3,4,5,0,1,2 | 0 | 1 |
| 4,5,7–33 | 各异 / Varies | 0 | 0 |

模 1 没有区分力。模 2、3、6 都给出 `[5,5,5,6,6,6]`，故单看段长无法区分三者。模型固定后，脚本才加载 [gr-history.json](../experiments/gr-history.json) 的 `decoded_tpc`，该字段与推得的段长相同。

Modulus 1 is uninformative. Moduli 2, 3 and 6 give identical run lengths. Modulus 6 distinguishes all six segments by residue on this sample. The script reads `decoded_tpc` only after fitting and finds the same vector. This same-board agreement provides a consistency check. The analysts already knew the history.

## 段内顺序 / Within-segment order

在固定 `a = 0` 的非退化精确解中，令 `k` 为段内从零起算的位置，尝试偏移量 `d = 1…32` 和方向 `s = 0,1`。64 组中仅 `d = 15, s = 0` 复现 33 对。若交换头两对，所有模 3 余数都保持不变，此公式族失去精确解。

For the informative fixed-start solution, use zero-based position `k` within segment `g`. Among 64 candidate shift/phase settings, only `(15, 0)` reproduces all 33 pairs. Swapping the first two pairs preserves mod-3 runs and breaks the exact fit.

```text
q_hat = 3*k + (g mod 3) + d * ((k mod 2) XOR int(g < 3) XOR s)
```

**可证伪预测**　在另一块同规格板上，先冻结规则与参数，封存对应历史读数。只用 CUDA 行预测段长，记录全部偏差，再揭盲比对。段长不符或任一 SM 对失配均须单列。当前样本无法证明这是硬件编号或解锁效果。

**Blind replication** requires a different board of matching configuration. Freeze the rules and parameters, predict from CUDA rows alone, record every pair error, then unblind the comparison vector. Report failed segmentation and mismatches. No recovery claim follows.

```sh
python -B tools/fit_logical_order.py --check
python -B -m unittest discover -s tests -p test_logical_order.py
```

[逐模数结果 / Full scan](../experiments/logical-order.json) · [源码 / Source](../tools/fit_logical_order.py)
