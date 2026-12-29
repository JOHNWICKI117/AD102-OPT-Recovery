# CUDA 计算基线

本次使用 64 位 Python 3.14.3、NumPy 2.5.5、Windows NVIDIA 驱动 621.24。PTX 8.0 由系统 nvcuda.dll 即时编译。驱动报告 CUDA UMD 13.5，不代表本机安装了完整的 CUDA Toolkit。本项目无需 nvcc 即可运行这些短测。有关接口可查阅 [CUDA 设备 API](https://docs.nvidia.com/cuda/cuda-driver-api/cuda_driver_api/group__CUDA__DEVICE.html) 和 [PTX ISA 第 9.7.16.5.8、10.8 节](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html)。不能把 SM 标识解码为本板物理 GPC、TPC 坐标。

## 结果与计数

|样本|FP32 FMA|FP16×2 FMA|Tensor MMA，FP16 输入与 FP32 累加|
|---|---:|---:|---:|
|A，汇总写回，五批中位 TFLOP/s|32.208|40.214|85.218|
|B，八项分别写回，五批中位 TFLOP/s|16.856|27.921|84.228|
|两轮每类不同 SM 标识数|66|66|66|
|两轮 CPU 对照不符数|0|0|0|

A 采用既有微基准，每批 24 次，每次 524,288 线程，校验最后一次的带索引汇总。另测 256 MiB 显存两种固定种子读回，按 4 MiB 分块，均无错误。此处只发布 A 的结果。B 和 C 的实现及结果均可用。

B 的 [verify.py](verify.py) 与 [kernels.py](kernels.py) 使用 PCI 地址选择 GPU。每批 12 次，每次 262,144 线程，5 批改变输入。每批最后一次回读每线程 8 个 32 位字，共 31,457,280 个。半精度成对打包。计时用 CUDA 事件，计算每线程每步 16、32、256 次浮点运算，乘以线程数、循环步数、计时内启动次数后除以毫秒数和 10⁹。只算目标运算。写回量、工作尺寸和输入均不同，不应把 A 和 B 的差异解释为显卡退化。两者都可能遗漏批内较早被覆盖的错误，也不能代表理论峰值。详见[脱敏汇总](../experiments/baseline.json)。

C 的 [matrix.py](matrix.py) 用五种种子生成非均匀的 16×16 和 16×8 矩阵，元素为 −7 至 7 的整数。每轮 8,192 个乘积，16 项内积的绝对值上界为 784。输入可由 FP16 精确表示，FP32 累加与独立 CPU int32 矩阵乘法逐项比较。每次启动均读回，不做吞吐量排名。共计 40,960 个矩阵、5,242,880 个标量，每次均有 66 个 SM，数值与线程索引错误均为零。五个输出的 SHA-256 与重新生成的 CPU 结果一致。[复验摘要](../experiments/matrix.json)

## 解释范围

由自动流程独立复测 C，每次启动均重新读回。相同的五个种子再次得到相同输出哈希，复测最高温度样本为 49°C。[复测摘要](../experiments/matrix-repeat.json)

A、B 的最高温度样本为 46°C，C 为 47°C。这些是短暂运行中的离散读数。未测试长时热稳定、高显存占用、所有指令、全部 FP 特殊值或完整 VRAM。C 也没有覆盖其他设备。三个结果都只支持当前可见拓扑下的计算基线。

[另见 13 轮间歇复测](repeatability.md)
