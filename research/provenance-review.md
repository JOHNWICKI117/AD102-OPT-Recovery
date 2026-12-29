# 黄色 OPT 的来源与样本独立性复核

2026-12-29 16:33 UTC。仅比对公开的已解码表、静态 JSON 文本、诊断输出与项目内的脱敏记录。所有引用均对应[本次索引](../references/provenance-review.json)中的固定版本。下文的位数是字段对照数，不能用作独立样本数。

**四张公开 2689 样本中，八个独立 OPT 标记在链侧解码记录里都已有对应项。** 同样，四个 RECONF 标记也在链侧出现。由此看，把这些 OPT 全部解释为 Windows 驱动临时生成的显示值，缺乏支持。仅靠某个标记出现在链侧，仍不能区分 OPT 与 RECONF 后续的行为。现有材料没有直接证明本机同源、物理不可逆、功能完好或存在可用恢复方式。

## M 的对照为何比单看汇总多一步

binulahi 的[字段汇总表](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/map/chain1_floorsweep.csv#L8-L56)将同一台设备的链侧解码值和诊断层值并列保存。[生成程序](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/tools/analyze_cards.py#L148-L186) 分别处理历史采样行和诊断窗口，随后比较结果。[字段组织](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/tools/empirical_schema.py#L344-L380)采用共同的物理槽顺序与字段定义。故这是同源设备的两条数据路径，不能将每份 CSV 另计为一次实验。

本次用精确整数核对每个 72 位字段，再分别与[逐位导出](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/map/chain1_bits.csv#L145-L216)和[逐 GPC 表](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/map/per_gpc.csv#L2-L49)核对。DISABLE 各 72 位乘四份，288/288 相同。RECONFIG 的[逐位段](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/map/chain1_bits.csv#L356-L427)也是 288/288 相同。这个总数包含整组关闭行和许多零值，真正与问题有关的是活动组内的 8 个 DISABLE 非零项及 4 个 RECONFIG 非零项。

|记录|字段表 DISABLE、RECONFIG 行|逐组表行|整组掩码|活动组的两个 DISABLE|活动组的 RECONFIG|
|---|---|---|---|---|---|
|M1|8、14|2–13|0x03f|6.0、7.0|8.0|
|M2|22、28|14–25|0x3c9|1.0、2.0|4.0|
|M3|36、42|26–37|0x05f|5.0、7.0|8.0|
|M4|50、56|38–49|0x05f|5.0、7.0|8.0|

下表按物理 GPC0–11 顺序列出每组六位的十进制掩码。两个字段在链侧和诊断侧逐项相等，故在此各列一份。[JSON 中的 M_chain_comparison.rows](../references/provenance-review.json)分别保留两侧向量和另两份导出向量，可以逐组重算。每项从低位到高位依次对应 TPC0–5。

|记录|活动 GPC|整组关闭 GPC|DISABLE|RECONFIG|
|---|---|---|---|---|
|M1|6、7、8、9、10、11|0、1、2、3、4、5|`63 63 63 63 63 63 1 1 0 0 0 0`|`0 0 0 0 0 0 0 0 1 0 0 0`|
|M2|1、2、4、5、10、11|0、3、6、7、8、9|`63 1 1 63 0 0 63 63 63 63 0 0`|`0 0 0 0 1 0 0 0 0 0 0 0`|
|M3|5、7、8、9、10、11|0、1、2、3、4、6|`63 63 63 63 63 1 63 1 0 0 0 0`|`0 0 0 0 0 0 0 0 1 0 0 0`|
|M4|5、7、8、9、10、11|0、1、2、3、4、6|`63 63 63 63 63 1 63 1 0 0 0 0`|`0 0 0 0 0 0 0 0 1 0 0 0`|

每一侧共有 4 × 12 × 6 × 2 = 576 位。整组关闭行占 288 位，活动行占 288 位。活动行中 DISABLE 的 144 位里有 8 个 1，RECONFIG 的 144 位里有 4 个 1。两层逐组按位异或，所有组的差异位数均为零。

坐标写作物理 GPC.TPC。上述标记从已解码数据逐项读出，位置不靠 66 SM 倒推。相对序号 0、1、2 则是把活动组按物理编号升序排列后才算出来的。四份公开诊断 JSON 每份各取一个整组掩码和 12 组 DISABLE、RECONFIG、STATUS，核对 37 项，合计 148 项。保存的窗口、完整可读字段和[公开诊断表](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/map/empirical_registers.csv)一致。这几种表示来自同一输入，校验一致可以发现转录问题，无法证明采集者手中的实物或原件未经加工。

**证据边界**　[逐位表的导出](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/tools/export_maps.py#L146-L161)与字段表共享采样和映射。没有重新采集或独立测量物理熔丝。导出程序对缺失值有补零分支，[校验逻辑](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/tools/verify_card.py#L145-L159)另行检查缺失及状态一致性。项目原有[布局计算](../tools/compare_layouts.py#L115-L129)只使用逐组数据与汇总，不应把其中的推算总量称为新读回。本次交叉比对增加了已发表字段层面的证据，未增加设备数量。

## 两种公开解码是否人为分配了前三组

**M 按物理索引导出。** [导出循环](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/tools/export_maps.py#L198-L221)对所有 12 个 GPC 取同编号字段，整组关闭也保留。[分析端](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/tools/analyze_cards.py#L46-L73)先累计标记，再生成活动组列表。未发现按活动序号直接指定前两个 DISABLE 或第三个 RECONFIG 的分支。

**N 从状态判定类别。** nvmmonkey 的[解码器](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/scripts/ad102_fusemap.py#L191-L216)逐物理组检查 STATUS 已关闭的 TPC。整组关闭优先，其次为 DISABLE、RECONFIG，最后保留无法解释项。因此若同时存在两个标记，文字分类可能掩盖重叠。此次直接核对[三个打印向量](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/scripts/ad102_decode.py#L79-L107)与各卡的公开非零字段，再计算序号。规格检查在生成向量后进行。N2 的 [4090 对照](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/docs/findings.md#L249-L257)确实出现 TPC1，排除了程序普遍只打印 TPC0 的解释，但该型号不纳入 2689 统计。

[汇总表编号](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/results/summary.md#L9-L13)与[逐卡文件顺序](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/results/decode.txt#L71-L249)不同。按原文中的设备标识作内存关联，未在本地报告中保留该标识。解码顺序为 **N6、N4、N7、N5、N3**。下表行号均从 1 开始。

|记录|汇总表行|三个向量所在行|活动组 DISABLE / RECONFIG|
|---|---|---|---|
|N3|9|231–233|6.0、7.0 / 8.0|
|N4|10|116–118|6.0、7.0 / 8.0|
|N5|11|196–198|5.0、6.0 / 7.0|
|N6|12|80–82|6.0、7.0 / 8.0|
|N7|13|149–151|3.0、6.0 / 7.0|

N3–N7 每份 JSON 在同样的 37 个字段中只显式保留 19 个非零值，包括所列三个标记。剩余 18 个没有单独列出。这批文本缺少按位置区分零和不可读的完整区间。[解码器的默认值](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/scripts/ad102_fusemap.py#L219-L235)会将缺项解释为零。用这一约定可以复现全部五份输出。**非零位置有文本支持，不能对全部未列位置作真实零值保证。** 这也限制了对保护位缺失的解释。

## 不能当作独立证据的部分

- H 的[历史矩阵](../experiments/local-history.json)与 [GR 标签](gr-evidence.md)依赖同一份禁用掩码。S 是[截图转录](../experiments/screenshot.txt#L1-L9)，截图中没有独立的设备身份绑定。H 与 B、S 与 A 物理布局各自重合，既不重复计数，也不声称是同一块板。C 的[脱敏证据](../references/community/c-paired.json)来自[一份双卡报告](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8189344115)，前后共六份附件，统计只计一次前态。C 的多个后态读回只检验同一报告的内部一致性。
- H、S、C 都带有同类诊断程序的输出。固定版 [ssdiag 按物理 GPC 采集向量](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L7652-L7698)，再[按已读字段分类](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L8902-L8929)。未知历史二进制版本的实现不可由此完全还原。M [引用 N 的先行工作](https://github.com/binulahi/ad102-fuse-map/blob/e9ba354b4056525ecb3665e7beada29d8d8b7cc1/docs/12-related-work.md#L3-L19)，N 又[采用 M 的部分高位映射](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/scripts/ad102_fusemap.py#L138-L151)，[ssdiag 说明](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/README.md#L403-L407)也注明依赖这两组资料。三条解码链共享字段定义，可能一起继承同一处解释错误。
- M1–M4 和 N3–N7 的公开设备标识分别为 4 个和 5 个不同值，两个集合无相同值。N 的逐卡标识与汇总表一一对应。未发现这九条记录之间直接重复同一设备标识的情况。相同位置模式仍多次出现。设备标识与实物身份未经现场确认，无法把这种去重推及其余 H、S、C。N [方法说明](https://github.com/nvmmonkey/ad102-fuse-map/blob/5579f71a637ac442b36b5fc9d8a1543d4d6780f5/docs/methodology.md#L82-L96)披露了按裁剪差异选样的过程，该段还沿用早期五样本口径。无法由此还原最终七条记录的完整入选过程。
- [本地比较器](../tools/compare_layouts.py#L65-L112)先从物理输入计算坐标，再以 0、1、2 作假设检验。[人工转录 N 的部分](../tools/compare_layouts.py#L132-L162)确实把各坐标的 TPC 下标固定为 0。此次公开 JSON 对照支持现有五条，但不能用该转录方式搜索新反例。再加入样本时须保留任意 TPC 下标与额外标记。[样本 C 校验器](../tools/check_sample_c.py#L44-L74)用于验证固定案例，不能充当通用筛选器。[汇总](../tools/compare_layouts.py#L174-L232)保留反例列表，[合成对照](../tests/test_layouts.py#L51-L80)和组合枚举未列入观察样本。

现有 12 份分层前态记录可归并为 7 种掩码和 6 种物理位置组合。未发现公开程序强制形成前三组排列或把合成测试计入样本的迹象。不能由此证明原始材料的真实性、随机抽样或物理层面的普遍规律。

## 怎样推翻当前判断

1. 预先按设备身份、完整性和阶段纳入 2689 原始前态，先记录所有缺项与不一致。若同型卡具有六个活动组、两个独立 DISABLE 和一个独立 RECONFIG，任何标记落在其他相对序号、非零 TPC 或重叠位置，且原文字段可核实，即反驳严格排序假设。相同 33 TPC 总数不能消除该反例。
2. 若同器件、同版本记录的已解码链侧字段和诊断字段在相同物理位置出现相反值，经完整性和采样时序核查仍然存在，就应撤回“这两层在所有可核对样本中相同”的扩展结论。链侧与显示层相符本身也不足以证明因果方向。
3. 新样本如存在活动组保护位、其他数量或其他类别，单独列为边界案例并保留在总体表中。无法判读的字段单列未知。不能先按前三组规则筛选后再用入选集证明规则。
