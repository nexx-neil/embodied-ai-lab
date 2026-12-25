# G1 EDU U2 · PC2 部署复现

本包固定了 SuperMimic e24 闪身步 Pro 的实机版本。模型 `e24_0355000` 配套 `shanshen_duosuomao_lean35kfs_pad2`，50 Hz，共 1097 帧，编号 0–1096。控制器是本项目 v2.1，推理和 500 Hz 底层发令均在 PC2。外接电脑用于复制、登录、监控和取日志。

| 你手上的电脑 | 用途 |
|---|---|
| 任意能用 SSH/SCP 的电脑 | 把包传给机器人 PC2，操作终端 |
| Ubuntu 22.04 x86_64，系统 Python 3.10 | 可选，在电脑上做隔离 MuJoCo 仿真 |
| G1 EDU U2 的 PC2，Ubuntu 20.04 aarch64，系统 Python 3.8 | 安装并运行实机控制器。已使用 NVIDIA Orin NX，29 自由度、三自由度腰、无灵巧手，LowState `mode_machine=5`、`mode_pr=0` |

先读[实机验收记录](evidence/README.md)。**打包复测中实时 DDS 全段曾超时或因倾角保护中止。新环境须先通过本机各项仿真，再考虑实机。** 新机器人需用只读检查确认构型、驱动与状态，现场由熟悉设备的人员操作吊架和遥控器。包中保留了原控制器、热阈值、关节限位和超时行为。

## 1. 在电脑上准备并验证仿真

### 从公开源码生成离线包

已经有离线包的读者可直接跳到下方解包步骤。公开仓库仅包含源码、实验记录和资源校验值。先阅读[来源与许可](docs/来源与许可.md)，确认符合模型与数据条款后，在联网的 Ubuntu 22.04 电脑上准备 Git、curl、GNU tar、Python 3.10 和约 3 GB 空间。从仓库根目录运行以下命令。打包不连接机器人。

```bash
cd g1/pc2
/usr/bin/python3 build_bundle.py
cd dist
```

脚本从 SuperMimic v1.1 只取匹配的 e24 策略、配置和动作，从固定提交获取 Unitree SDK、MuJoCo 场景与 Cyclone DDS，并校验两个架构的依赖。构建过程中按 [assets.sha256](assets.sha256) 校验全部外部文件。缓存保存在 `.cache/`，可用 `--offline` 复用已填充的缓存。已有输出时用 `--out 新目录` 指定空目录。若资源失效或哈希不符，停止并核查上游版本，保留原有校验。

### 解包并测试

从压缩包所在目录运行。需要 Bash、GNU tar 和 sha256sum。若在 Windows 上操作，下列 Linux 命令可从 Linux 终端运行，实机控制仍在 PC2。

```bash
sha256sum -c g1-pc2-deploy-v1.tar.gz.sha256
mkdir -p ~/g1-work
tar -xzf g1-pc2-deploy-v1.tar.gz -C ~/g1-work
cd ~/g1-work/g1-pc2-deploy-v1
sha256sum --quiet -c MANIFEST.sha256
```

在**仿真电脑 Ubuntu 22.04** 安装系统工具。已有工具可跳过 apt；主机至少留 2 GB 可用。随包 Python 依赖均从本地安装。

```bash
sudo apt install build-essential cmake python3-dev python3-venv iproute2 util-linux libssl-dev libgl1
bash setup.sh sim
bash sim.sh standby
bash sim.sh bridge
bash sim.sh full
bash sim.sh stall
```

- `setup.sh sim` 编译通信桥并运行 CPU ONNX 自检。看到 `Offline ONNX OK`。一次推理达 20 ms 时应排查资源和调度。
- `standby` 逐物理步运行单组 GROUND Sim2Sim。报告在 `deploy_artifacts/reports/`，判据为 `pass 1/1`、无跌倒和中止。这一步不依赖墙钟或 DDS。
- `bridge` 需要 `ALL PASS`，覆盖 CRC、DDS、发令、看门狗和退出。
- `full` 需要到 1096、进入 `STANDBY_POST`、预定阻尼退出和 `full: PASS`。
- `stall` 在仿真舞段注入卡顿，需要进入 DAMP、出现 `main loop stalled` 和 `stall: PASS`。
- DDS 结果在 `deploy_logs/sim/`。桥自测用 domain 2，闭环用 domain 1，均要求私有网络命名空间内仅见 `lo`。若系统拒绝 `unshare`，可在允许用户网络命名空间的 Ubuntu 或隔离的 Linux VM 上执行。选用家目录解包，隔离测试会挂载私有 `/tmp`。CPU 负载影响实时闭环，排查 `sim.log` 里的 RTF 和 `runner.log` 的首个触发条件。实时闭环中止必须按失败记录，逐步仿真通过只回答动作和控制回路的数值表现。

## 2. 连 PC2，复制并安装

先由设备管理员确认 PC2 的登录账号、实际地址、子网和主机指纹。电脑有线网卡选同网段未占用的地址，避免与 VPN 或默认路由冲突。用 `ip -br -4 addr` 和 `ip route get PC2实际地址` 核对路由。保留机载内部控制网络。首次 SSH 登录时按管理员给出的指纹核对。以下命令会提示输入登录目标。

在**电脑终端**、原压缩包所在目录运行。示例 `G1_HOST` 按现场改。

```bash
read -rp 'PC2 用户名@地址 > ' G1_HOST
scp g1-pc2-deploy-v1.tar.gz g1-pc2-deploy-v1.tar.gz.sha256 "$G1_HOST:"
ssh "$G1_HOST"
```

登录时如果 PC2 的 shell 问 `ros:foxy(1) noetic(2)?`，按本机环境选择，本次使用 `1`。控制器使用自己的 Python 和 DDS 环境。

在 **PC2 终端**运行。已具备系统工具和 tmux 依赖的 PC2 跳过 apt。这一步安装基础系统包需要经管理员同意。没有互联网时可由管理员用同版 Ubuntu arm64 软件源的离线包安装这些系统依赖。

```bash
sudo apt install build-essential cmake python3-dev python3-venv iproute2 util-linux libssl-dev libevent-2.1-7 libtinfo6 libutempter0
cd ~
sha256sum -c g1-pc2-deploy-v1.tar.gz.sha256
mkdir -p ~/g1-work
tar -xzf g1-pc2-deploy-v1.tar.gz -C ~/g1-work
cd ~/g1-work/g1-pc2-deploy-v1
bash setup.sh pc2
```

`setup.sh pc2` 在当前目录构建 Cyclone DDS、C++ 桥、Python 虚拟环境，并解包随附的 tmux。看到 `Ready: pc2` 即完成安装和模型自检。安装不会启用电机或配置开机自启。运行环境包含绝对路径，安装后保持目录位置。下一版解包到新目录，完成检查后再启用；旧版可直接进入原目录启动。

## 3. 只读检查

在 **PC2 包目录**运行：

```bash
bash pc2.sh check
```

实机基线绑定 PC2 的 `eth0` 和 DDS domain 0，机器人内网为 `192.168.123.0/24`。接口不同的 PC2 需要核对物理连接和控制器的接口绑定，再单独复验。

通过标志是 `[read-only] Preflight complete. No motor writer.`，伴随 `mode_machine=5 mode_pr=0`、新鲜的 LowState、CRC 0、关节无异常、`CheckMode` 的 `name` 为空、无其他 `rt/lowcmd`。电量从原厂界面查。发现仍有原厂 `ai` 或其他发布者时，由现场人员在吊架承重下按这台机的官方流程进入 debug，之后再做一次只读检查。[原厂模式与上游复现说明](https://github.com/NJU-R-L-Group-Embodied-Lab/SuperMimic-Repro-Sim2Real/blob/f8f60d7bbdba68468c050ef100af02d752ca238e/docs/DEPLOY_G1.md#g1-model-ai-mode-and-debug-mode)

## 4. 按阶段实机验收

这几个命令都在 PC2 包目录里运行。每次等待终端的 `yes` 提示，现场人员确认吊架、人员、遥控和停止条件后输入。每轮只有一套控制器。

| 阶段 | 启动 | 现场操作和通过条件 |
|---|---|---|
| 悬吊停止 | `bash pc2.sh run air` | 吊架完全承重。输入 `yes` 后看见 `PASSIVE`，按 **L2+B**，日志出现 `PASSIVE -> DAMP: remote L2+B`。随后 **Ctrl+C**，确认桥退出。首次接入还需由现场人员确认关节方向、活动范围和装载。AIR 也可单独演练摆正，先收尾停止测试，再在新会话用 **L2+↑** 验证悬吊下的腕髋间隙。 |
| 有保护的承重站立 | `bash pc2.sh run feet` | **L2+↑** 进入 `INTERP → HOLD`，摆正约 5.5 s。保留吊架保护，双脚平放并承担大部分重量后 **R1+A**，看到 `HOLD -> STANDBY_PRE` 和稳定状态。FEET 只验站立。随后恢复吊架承重，按 **L2+B**、**Ctrl+C**。 |
| 完整闪身步 Pro | `bash pc2.sh run ground` | 从 `PASSIVE → INTERP → HOLD → STANDBY_PRE` 重新走。现场先检查整个舞段的活动空间、吊架行程、绳索转动和线缆。控制台出现 **`R1+X: would be ACCEPTED`** 且现场就绪后，按 **R1+X**。应到第 1096 帧和 `STANDBY_POST`。确认短时舞后站立后，恢复吊架承重，再按 **L2+B**、**Ctrl+C**。 |

- `HOLD` 是摆正后的固定关节位置保持。策略平衡从 `STANDBY_PRE` 开始。承重、足底接触和腕髋间隙由现场人员确认。
- `R1+A` 关节误差需 **<0.10 rad**，速度 **<0.50 rad/s**，相对首帧倾角 **<10°**。拒绝时看日志的关节名和误差，复核足底接触与悬吊受力。若仍拒绝，按承重顺序收尾，处理原因后重开。
- 温升预测至少需要 10 s 样本，启舞由实时准入判定。第一次 FEET 左踝横滚温度达到 81°C 并触发 DAMP。出现热拒绝或明显温升时收尾，等冷却再测。
- 阻尼让关节失去位置刚度。正常收尾先由吊架承重，再触发阻尼。完成后用 `bash pc2.sh status` 查 `exited=1` 和控制桥退出记录。单舞段播放后想重跑，先完成收尾，再启动新会话。
- 如果重登后看到同名会话，运行 `bash pc2.sh attach` 或 `bash pc2.sh status` 看最新状态。tmux 从会话脱离的按法是 **Ctrl+B**，松开后按 **D**。这个动作只关掉当前显示连接。

## 5. 独立运行和回收

**断互联网**可正常运行，Python 依赖、模型和动作都在 PC2。**拔电脑端诊断网线**是不同的验收项目：

1. 先验过带线版悬吊停止。发起一个新的 AIR 会话并进入 PASSIVE，吊架全程承重。用 **Ctrl+B、D** 脱离终端，再拔电脑端诊断线。记录拔线和按键时刻，几秒后按遥控 **L2+B**。
2. 插回电脑端网线并重新登录 PC2，`bash pc2.sh attach`。验证日志记录按键时已由 `PASSIVE → DAMP`，然后现场确认吊架承重，按 **Ctrl+C** 结束。读取桥的退出记录。
3. 完整活动状态的诊断断线、遥控链路本身失联及停止兜底应分项验收。无诊断显示时看不到实时启舞准入。包内 GROUND 复现流程保留诊断线和控制台；用 Linux 工作站开始新一轮时照第 4 节操作。

每轮在 PC2 的 `deploy_logs/v21/` 生成同名前缀的 `.console.txt`、`.bridge.txt` 和 `.npz`。确认退出后从 **电脑终端**取日志，把示例日期改成 PC2 实际文件名前缀：

```bash
mkdir -p logs
read -rp 'PC2 用户名@地址 > ' G1_HOST
RUN=run_20261225_201034
scp "$G1_HOST:g1-work/g1-pc2-deploy-v1/deploy_logs/v21/$RUN.*" logs/
```

在已执行 `setup.sh sim` 的电脑包目录，运行 `source ./runtime.sh` 后用 `python review-run.py /实际路径/该轮.npz --expect real`。核对末帧、DAMP 原因、桥退出、温度和发送失败。相对时间来自控制器单调时钟，用现场事件配合对齐视频。

## 后续训练

按[自训策略部署与版本记录](docs/自训策略部署.md)走完导出、等价性、隔离仿真、机载只读、分阶段上机。只复现 e24 时无需安装训练环境。

[来源、版本和许可](docs/来源与许可.md) · [验收证据](evidence/README.md)
