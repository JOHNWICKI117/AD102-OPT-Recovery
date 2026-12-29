# 历史 GR 计数能区分哪一种 AD102 布局

**两份矩阵的活动行按顺序压缩后都得到 5、5、5、6、6、6。** 历史文本 H 的六个 GR 单元合计 33 TPC，按每 TPC 两个 SM 换算为 66 SM。H 自身的整组禁用掩码和 STATUS 指向 `0x21f` 那份布局。只凭 GR 计数，无法将本轮显卡的物理位置归入 H 或截图 S。这次只读已有文件，没有采集新寄存器值。

## 复算过程与来源

[脱敏结果](../experiments/gr-history.json)保留计数字、印出的计数与按组 STATUS。行号从原始 UTF-16 文本的第 1 行起算。

|原件行号|观察|独立核对的内容|
|---|---|---|
|54–58、88|AD102 对应设备 `10de:2689`，SUBSYS `41621458`，A1，VBIOS `95.02.6c.00.32`，Windows 驱动 621.24|与历史设备清单、识别结果和已保存的三份用户态清单按各自可见的共同字段核对|
|625|GR 拓扑字 `0x08040006`|低 5 位为 6，与六个可读 GR 单元一致|
|642–649|unit0–2 的 UNITS 各为 `0x00440005`，unit3–5 各为 `0x00440006`|逐字取低 5 位后得到 5、5、5、6、6、6。加和 33，与打印的 GR 总量和 STATUS 总量均相符|
|651、662–663|文本说明映射取自 STATUS，active mask 为 `0xde0`，STAT_GPC 为 `0x21f`|对 12 位禁用掩码取反得到 `0xde0`。按置位顺序还原 GPC 标签，再核对活动行的逐项计数|

固定上游代码中，[逻辑下标到物理标签的函数](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L9768-L9808) 在活动掩码中按置位顺序取对应 GPC。[单元数值](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L9809-L9820) 另取 UNITS 的低 5 位。[映射说明](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L10030-L10050) 与原件的叙述相符。这里只能对照代码语义，未用历史可执行文件做构建等价验证。

## 同一逻辑向量的两种物理解释

|输入|禁用掩码|unit0 至 unit5 对应的物理 GPC|由 STATUS 预测的 TPC 数|与 H 掩码及逐行 STATUS 同时相符|
|---|---|---|---|---|
|[历史日志 H](../experiments/local-history.json)|`0x21f`|5、6、7、8、10、11|5、5、5、6、6、6|是，同一份原文|
|[截图转录 S](../experiments/screenshot.json)|`0x03f`|6、7、8、9、10、11|5、5、5、6、6、6|否|

H 打印的 `unit0→GPC5` 已使用 H 的掩码。若把同一个标签再用于证明该掩码正确，就重复使用了同一条证据。两次运算相同的逻辑计数，也不提供关闭的 TPC 坐标或原因。H 与 S 的保护位差异另见[历史矩阵复核](../experiments/crosscheck.md)。

## 启动与身份关联

三份后续清单与历史资料的启动时间在本地核对时一致。历史材料中 CUDA 报告 66 SM，NVAPI 与 NVML 均报告 8448 核心。

这些信息支持同一 Windows 启动周期和同一设备配置的解释。GR 原件自身缺少独立的启动会话标识，未采集硬件唯一标识，系统启动时间也不能排除期间发生 GPU 复位、驱动重载或其他变化。故将 `same_boot_proven_by_gr_log` 保持为假。文件系统修改日期、时间顺序或总数量都不能独立证明当前寄存器状态。

## 离线验证

    python -B tools/validate_gr.py
