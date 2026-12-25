# Embodied AI Lab · 具身智能实验笔记

从仿真里测量运动误差，到机载电脑上运行控制器。首个案例是 **Unitree G1 EDU U2 的闪身步 Pro**，使用 [SuperMimic 复现项目](https://github.com/NJU-R-L-Group-Embodied-Lab/SuperMimic-Repro-Sim2Real) 发布的 e24 策略。原机首轮完成第 0–1096 帧，约 21.90 秒，随后进入舞后平衡站立。

| 想了解什么 | 从哪里开始 |
|---|---|
| 世界模型连续预测两秒，误差会有多大？ | [Exp001 · 仿真方法、曲线与数据](g1/experiments/README.md#exp001--世界模型能预测多远) |
| 同一段舞蹈，哪套策略跟得更准？ | [Exp002 · 动作跟踪与双模型对照](g1/experiments/README.md#exp002--策略能否跟完参考动作) |
| 怎么从源码打包，在 MuJoCo 里验证，再到 PC2 部署？ | [Exp008 · 从零部署手册](g1/pc2/README.md) · [实机与仿真记录](g1/pc2/evidence/README.md) |
| 以后换成自己训练的策略，要重新验证什么？ | [自训策略导出、对齐与验收](g1/pc2/docs/自训策略部署.md) |

## 第一次看，先从一张图开始

![e24 闪身步 Pro 的关节误差、骨盆距离与单关节误差](g1/experiments/results/e24_tracking/errors.png)

上图来自 **MuJoCo Warp 仿真**。第一行看全身 29 个关节的平均误差，第二行看骨盆偏离参考轨迹多远，第三行看单个关节的误差。整段关节平均绝对误差为 8.20°，骨盆平均距离为 12.03 cm。可以用[逐帧数据](g1/experiments/results/e24_tracking/errors.csv)对照[转身与落地细节](g1/experiments/results/e24_tracking/spin_detail.png)。

## 实验进度与限制

- **仿真与评测**已完成世界模型预测、e24 配套动作跟踪和 e11c/e13i 同动作对照。独立训练与新动作泛化测试仍在计划中。
- **公开版打包**已在 Ubuntu 22.04 x86_64 用本地缓存重建，校验 1,108 个外部文件。干净解包后通过仿真环境安装、通信桥编译及 CPU ONNX 自检。完整在线冷启动和另一台 PC2 的安装尚未验证。
- **实时 DDS** 曾完成两轮完整仿真。原离线包交付前复测出现过 [LowState 超时](g1/pc2/evidence/package-dds-full-stale-result.txt) 和 [倾角保护中止](g1/pc2/evidence/package-dds-full-rtf-result.txt)。[逐步仿真通过](g1/pc2/evidence/package-test.md) 只说明该组数值测试通过。
- **原机实测**使用 29 自由度、三自由度腰、无灵巧手的 G1，PC2 运行 50 Hz 策略和 500 Hz 通信桥。首次承重站立时左踝横滚温度达到 81°C，触发阻尼。后续完整舞段使用原保护门限，保留外接诊断线。遥控器失联保护与断线完整舞段仍待独立验收。

> **实机安全**　低层控制会直接驱动电机。先在隔离环境完成仿真。任何保护中止都应先查原因。实机需由熟悉设备的人员配合吊架、防坠、清场和遥控停止测试，按设备手册逐阶段验收。

## 获取代码与资源

```bash
git clone https://github.com/nexx-neil/embodied-ai-lab.git
cd embodied-ai-lab
```

只看结果可直接打开 [g1/experiments/results](g1/experiments/results)。复现部署请按[手册第 1 节](g1/pc2/README.md)生成本地离线包。仓库保留上游源码署名、版本、资源地址和校验值，模型、动作及二进制依赖由脚本从上游获取。使用前请阅读[来源与许可](g1/pc2/docs/来源与许可.md)。
