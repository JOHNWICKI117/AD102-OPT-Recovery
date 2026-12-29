# AD102 间歇复核 / Intermittent matrix checks

[公开记录 / Public records](../experiments/repeatability.json) · [采集程序 / Collector](repeatability.py) · [矩阵与 CPU 对照 / Matrix and CPU reference](matrix.py)

| 指标 / Metric | 结果 / Result |
|---|---:|
| 基线 / Reported cores and SM count | 8,448 cores, 66 SM |
| 单次启动轮数 / Rounds with one launch each | 13 |
| 相邻起点间隔 / Start gap | 10.0000–10.0005 s |
| 首末轮起点跨度 / First to last start | 120.0022 s |
| 标量 / Output scalars | 13 × 1,048,576 = 13,631,488 |
| 索引 / Lane indices | 13 × 262,144 = 3,407,872 |
| 标量错误、索引错误 / Scalar and index mismatches | 0, 0 |
| 输出字节摘要一致 / Matching output digests | 13/13 |
| 每轮观察到的不同 SM 编号数 / Distinct SM IDs per round | 66 |
| 离散读数 / Sensor readings | 39 × (44–47 °C, 3–24% GPU) |

每轮使用种子 `1229 + 997 × i`，其中 `i = 0…12`。每轮 8,192 个 warp 分别执行一次 FP16 输入、FP32 累加的 16×8×16 MMA。输入为 −7 至 7 的整数，点积绝对值至多 784，可精确比较。CPU 用 int32 计算参考值，逐个对比回读标量，再将参考值转换为 FP32 比较完整输出的摘要。

Round `i = 0…12` uses seed `1229 + 997 × i`. Each of 8,192 warps executes one 16×8×16 MMA with FP16 inputs and FP32 accumulation. Integer inputs from −7 through 7 bound each dot product by 784 in magnitude. This permits exact comparisons against CPU int32 products and digest comparison against the CPU results converted to FP32.

每轮在开始、复制前、回读校验后三次采样。利用率可能跨采样复用同一窗口。复制到回读的主机耗时包括传输及同步。观察到的 SM 编号数无法定位物理 GPC/TPC。短任务与离散读数不能证明持续稳定性、峰值温度、吞吐量或核心恢复。

Readings come from the start, before copying, and after checking the readback. Utilization readings may share a sampling window. Host timing includes transfers and synchronization. Observed SM counts do not locate physical GPCs or TPCs. These short checks cannot establish sustained stability, peak temperatures, throughput or core recovery.

## 离线核验 / Offline verification

```text
python -B tools/summarize_repeats.py --check
python -B tools/summarize_repeats.py --check --local
```

第一条仅检查公开逐轮数据的结构、约束与汇总，无法独立证明采集真实性。第二条额外比对本地报告和逐行记录、输出摘要、SM 直方图及脱敏结果。省略全部参数会从唯一归档重建公开记录。多个归档时使用 `--local DIR` 指定目录，配合 `--check` 只核验。以上操作均不运行 GPU。

The first command checks public records and recomputes totals. It cannot independently authenticate the run. The second also compares the local report and journal, output digests, SM histograms and redacted result. With no flags the script regenerates the public record from a single archive. Use `--local DIR` to select one of several archives and add `--check` to verify without writing. All modes are CPU-only.
