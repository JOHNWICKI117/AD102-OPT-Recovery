# AD102 寄存器证据核对

**本机旧日志支持文字记录中的编号。截图显示另一组掩码。** 两份输入都推得 33 个活动 TPC 和 66 个 SM，单凭运行时 SM 数量无法选出正确坐标。这里的坐标是上游按零起点打印的掩码槽位。没有本次新采集的同卡寄存器快照，就不能宣布任何一组坐标已获本次实测确认。

| 项目 | S · 附件截图 | H · 本机既有日志 |
|---|---|---|
| AD102、PMC_BOOT_0 | 0x192000a1 | 0x192000a1 |
| STAT_GPC / OPT_GPC_DISABLE | 0x03f / 0x03f | 0x21f / 0x21f |
| 组级关闭 | GPC0–5 | GPC0–4、9 |
| 活动组内独立 OPT | GPC6.TPC0、GPC7.TPC0 | GPC5.TPC0、GPC6.TPC0 |
| 活动组内独立 RECONF | GPC8.TPC0 | GPC7.TPC0 |
| CTRL、OVR、OPT_GPC_DEFECTIVE | 全零 | 全零 |
| DEFECTIVE 和 DISABLE_CP | 均全零 | 两表各为 GPC3=0x20、GPC9=0x10，其余为零 |
| 组内保护位 | 未见 | GPC3.TPC5、GPC9.TPC4 |
| GPC0 至 11 的活动 TPC 数 | 0 0 0 0 0 0 5 5 5 6 6 6 | 0 0 0 0 0 5 5 5 6 0 6 6 |
| 每组推算 SM 数 | 0 0 0 0 0 0 10 10 10 12 12 12 | 0 0 0 0 0 10 10 10 12 0 12 12 |
| BAR1 窗口 | 256 MiB | 16384 MiB |

组掩码异或得到 `0x220`，发生差异的是第 5、9 位。S 有 36 个组级屏蔽单元。H 也有 36 个，其中两个被单独计入 DEF，所以 H 的摘要显示 34 个组级关闭、2 个 DEF。两组结果均满足 33 + 2 + 1 + 36 = 72。BAR1 差异只说明两份记录的运行环境不同或来源有别，不能解释拓扑差异。

## 层模型的适用边界

按 [ssdiag 的 Ada 表](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L8651-L8715) 和 [矩阵分类函数](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L8839-L8918) 核对，每槽只接受 6 个有效位。截图中 `layers` 行省略了 CTRL。上游分类代码和 [rc6 说明](https://github.com/physicsdolphin/nv-uefi-unlocker/releases/tag/v2.3.0-rc6) 给出更完整的解释模型。

```text
effective_rec = RECONF & ~OVR
predicted_status = OPT | CTRL | effective_rec
whole_off[g] = bit(STAT_GPC, g)
active[g,t] = !whole_off[g] && !bit(STATUS[g], t)
protection[g] = DEFECTIVE[g] | DISABLE_CP[g]
```

S 和 H 的 12 行都符合该模型。两份日志的 CTRL、OVR 均为零，所以它们无法区分含 CTRL 与不含 CTRL 的公式，也无法验证 OVR 非零时的行为。模型解释可见层之间的关系，无法判定 OPT 上游是否为一次性熔丝、启动时锁存、影子副本或其他配置源。无保护标记不证明电路无缺陷。STATUS 导出的 SM 数也不表明驱动调度了这些单元。

[上游 rc5 的 0.9.5 修订说明](https://github.com/physicsdolphin/nv-uefi-unlocker/releases/tag/v2.3.0-rc5) 记录了 0.9.4 及更早版本对高编号 GPC 的 RECONF 和 DEF/CP 映射问题。截图的目录名无法确定二进制版本。图中已有 12 槽及高编号映射注记，且两组记录从 STAT_GPC 到低编号 GPC3 的 DEF 均不同。现有证据既不支持统一移动一位，也无法把差异直接归结为该旧版问题。活动 GPC 的连续序号与掩码槽位应分开处理，见[上游映射注释](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L7969-L7979)。

## 来源与复验

- S 是[截图字段手工转录](../experiments/screenshot.txt)。
- H 是[历史诊断摘录](../dumps/history/local-tpc.txt)。原文 L662–666 为数组，L670–683 为矩阵和统计。
- 下一份新快照必须独立保留采集日期、匿名卡标识、BDF、VBIOS、工具哈希和驱动状态。原始来源无法确认时保留两组，不能混合逐字段填空。复验应对同一设备分别比对原始掩码、组掩码、保护位和 CUDA 可见数。

```powershell
python -B tools/topology.py experiments/screenshot.txt
python -B tools/topology.py dumps/history/local-tpc.txt
python -B -m unittest discover -s tests -p test_topology.py -v
```

[解析器](../tools/topology.py) 只读取文件。支持 UTF-8、带 BOM 的 UTF-16 与 ANSI 颜色码，可用 `-o` 保存 JSON。返回 0 表示所查字段内部自洽，1 表示缺失、越界、矛盾或多段掩码不一致，2 表示输入错误或不支持的类型。多段结果分别保留。原始值以源文件为准，解析结果用 null 标记无效值。若存在 issues，逐行归因只用于排查。合成数据测试中的 68 SM 是公式预测值，未做任何设备状态实验。
