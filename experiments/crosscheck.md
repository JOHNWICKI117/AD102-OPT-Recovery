# 历史拓扑的离线复验

**两份记录的总量相同，但各自需要不同的掩码。** 从既有日志 H 和截图转录 S 独立推得 33 个活动 TPC，各对应 66 个预期 SM。两份输入的活动组内都要同时保留 OPT 和 RECONF 项才能解释所有 STATUS 位。这个结果无法证明屏蔽的物理来源、时序、可变性或硬件恢复能力。

## 输入与差异

H 取自 UTF-16 日志第 662–666、669–683 行，S 来自截图手工转录。每条记录只含分析所需字段。

| 数据 | H · [日志摘录](../dumps/history/local-tpc.txt) / [解析结果](local-history.json) | S · [截图转录](screenshot.txt) / [解析结果](screenshot.json) |
|---|---|---|
| 组关闭掩码 | 0x21f | 0x03f |
| 组内独立 OPT | GPC5.TPC0、GPC6.TPC0 | GPC6.TPC0、GPC7.TPC0 |
| 组内独立 RECONF | GPC7.TPC0 | GPC8.TPC0 |
| 保护标记 | GPC3.TPC5、GPC9.TPC4，均在整组关闭行 | 未见 |

STAT_GPC 两表相异位为 5、9。逐行比较，STATUS 的差异出现在 GPC5、8、9，OPT 在 5、7、9，RECONF 在 7、8，DEFECTIVE 和 DISABLE_CP 均在 3、9。CTRL 和 OVR 均无差异。三处独立关闭单元的编号表面偏移一位，整体掩码无法用这项偏移解释。详见[寄存器核对](../research/registers.md)。

## 对照试验

每次固定同一份观测数据，改变一个布尔模型项，统计预测与 STATUS 不同的位数。每份记录含 6 个活动 GPC，各有 6 个槽位。表中每列只统计这 36 个槽位，避免把整组关闭混入独立 TPC 差异。完整式还额外核对每份记录全部 12 行，通过 72/72 位。

| 用于解释观测的式子 | H 不符位数 | S 不符位数 |
|---|---:|---:|
| `OPT ∨ CTRL ∨ (RECONF ∧ ¬OVR)` | 0 | 0 |
| 省略 OPT | 2 | 2 |
| 省略 RECONF 项 | 1 | 1 |
| 省略 CTRL | 0 | 0 |
| 省略 OVR | 0 | 0 |

两份记录中 CTRL 和 OVR 始终为零，单靠它们无法检验这两项。独立枚举四个布尔量全部 16 种组合，省略 CTRL 会改变其中 3 种预测，省略 OVR 会改变 1 种。该枚举只检验代数关系，不代表所有组合均可能出现在硬件上。

## 本地复验

从项目根目录执行以下命令。首条只读校验既有脱敏文件与两份 JSON，逐项复算上表及差异位置。第二条运行 12 项解析测试。两条命令本轮均通过。

```powershell
python -B -Werror tools/replay.py
python -B -Werror -m unittest discover -s tests -p test_topology.py -v
```

摘录与转录按 UTF-8 LF 保存，哈希覆盖换行字节。
