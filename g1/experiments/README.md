# G1 仿真实验

可以直接读 [results](results) 中的 CSV、曲线和评测摘要。下面的两组实验使用已发布的 SuperMimic 权重。复跑脚本将新结果写入 `outputs/`，保留已归档的结果。

## Exp001 · 世界模型能预测多远

从 e24 配套舞段选 32 个起点，用 MuJoCo Warp 记录后续控制和状态。给世界模型起始状态、环境参数和这些控制量，让它连续预测，中途不再用仿真状态纠正。表中每行取对应预测窗口的最后一步。

| 预测长度 | 关节平均绝对误差 | 骨盆位置平均误差 |
|---|---:|---:|
| [20 步 · 0.4 秒](results/exp001/32x20/errors.csv) | 1.37° | 23.58 mm |
| [50 步 · 1 秒](results/exp001/32x50/errors.csv) | 2.42° | 177.86 mm |
| [100 步 · 2 秒](results/exp001/32x100/errors.csv) | 8.78° | 1,163.02 mm |

![预测时间与关节和骨盆误差](results/exp001/32x100/errors.png)

CSV 还记录了匀速外推误差。匀速基线没有收到后续控制量，只能作参考。这里的 2 秒是离线预测时长，不能用来估计摄像头延迟。

## Exp002 · 策略能否跟完参考动作

把仿真机器人与同一时刻的参考动作对齐，去掉初始化帧和自动重置。完成步数和回报来自上游基准评测，关节角误差与骨盆距离来自单独采集的轨迹。

| 参考动作 | 策略与基准记录 | 完成步数 | 归一化回报 | 29 关节平均绝对误差 | 骨盆平均距离 |
|---|---|---:|---:|---:|---:|
| 闪身步 Pro | [e24](results/e24_benchmark.json) | 1097/1097 | 0.8054 | 8.20° | 12.03 cm |
| 普通闪身步 | [e11c](results/e11c_benchmark.json) | 359/359 | 0.8996 | 3.72° | 11.40 cm |
| 普通闪身步 | [e13i](results/e13i_benchmark.json) | 359/359 | 0.9499 | 3.83° | 4.98 cm |

同一段普通闪身步上，e13i 的骨盆平均距离更小，关节误差略大。e13i 训练时见过这段动作，泛化能力需要另选未见动作验证。e24 使用另一段动作，单独看它的完成情况。

[普通闪身步逐帧对照](results/comparison.csv) · [e24 逐关节数据](results/e24_tracking/errors.csv) · [转身与落地细节](results/e24_tracking/spin_detail.png)

![普通闪身步两套策略的关节和骨盆误差](results/comparison.png)

## 在训练环境复跑

使用支持上游 CUDA 环境的 Linux 电脑和 uv。先看[来源与许可](../pc2/docs/来源与许可.md)。从当前目录开始，在同一终端执行。这里的 Python 3.12 环境与 PC2 部署环境相互独立。

```bash
git clone https://github.com/NJU-R-L-Group-Embodied-Lab/SuperMimic-Repro-Sim2Real.git
cd SuperMimic-Repro-Sim2Real
git checkout --detach f8f60d7bbdba68468c050ef100af02d752ca238e
uv sync --frozen --python 3.12
```

从 [v1.1](https://github.com/NJU-R-L-Group-Embodied-Lab/SuperMimic-Repro-Sim2Real/releases/tag/v1.1) 获取 e24 压缩包，放在当前上游目录。也可复用部署打包时生成的缓存。先校验文件，再解出训练端使用的两项。

```bash
echo '16a85ae9df669e2516c721050d2fa5fe2fa67627ac5b2edc76a3271732afaf9d  e24_0355000_lean35kfs.tar.gz' | sha256sum -c - &&
tar -xzf e24_0355000_lean35kfs.tar.gz deploy_artifacts/ckpts/e24_0355000.pt \
  data/npz/lean35kfs_only/shanshen_duosuomao_lean35kfs_pad2.npz
```

运行世界模型预测和 e24 跟踪实验。每个脚本会打印输出目录。若要复现回报，单独运行最后的基准命令。

```bash
for steps in 20 50 100; do
  uv run --frozen --with matplotlib python ../exp001.py --steps "$steps" --windows 32
done
uv run --frozen --with matplotlib python ../exp002.py
uv run --frozen python scripts/eval_benchmark.py --ckpt deploy_artifacts/ckpts/e24_0355000.pt \
  --npz-dir data/npz/lean35kfs_only --clips shanshen_duosuomao_lean35kfs_pad2 \
  --num-envs 1 --out ../outputs/exp002/e24_benchmark.json
```

可选对比实验使用 [v1.0](https://github.com/NJU-R-L-Group-Embodied-Lab/SuperMimic-Repro-Sim2Real/releases/tag/v1.0) 的两个压缩包。核对发布页哈希后放在同一上游目录，再运行以下命令。

```bash
mkdir -p deploy_artifacts
for model in e11c_0220000 e13i_0291000; do
  tar -xzf "$model.tar.gz" -C deploy_artifacts "$model/ckpt_$model.pt"
done
uv run --frozen python scripts/data/csv_to_npz_batch.py --input-dir motions/custom_dance \
  --pattern shanshenbu.csv --input-fps 30 --output-fps 50 --workers 1 \
  --output-dir ../outputs/exp002/motions
uv run --frozen --with matplotlib --with imageio --with imageio-ffmpeg python ../exp002_compare.py
```
