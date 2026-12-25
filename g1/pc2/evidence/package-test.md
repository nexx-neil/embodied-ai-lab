# 原始离线包交付前验证

以下是首次内部打包时的结果。公开版重新打包后的验证范围见仓库首页。

在 Ubuntu 22.04 x86_64、系统 Python 3.10 的干净解包目录完成。

| 检查 | 实测结果 |
|---|---|
| `bash setup.sh sim` | 通过。构建 Cyclone DDS 和 x86_64 通信桥。e24 离线自检确认 29 关节、1097 帧、50 Hz，CPU 推理 p50/p99/max 约 1.34/1.76/1.76 ms。 |
| `bash sim.sh standby` | GROUND 单组逐物理步仿真 1/1 通过，0 跌倒、0 中止。[报告](SIM2SIM_standby_package_smoke_wc_wr_imu_e24_0355000.md) |
| `bash sim.sh bridge` | 回环 DDS 的 CRC、LowCmd、桥看门狗和退出全部通过。[桥自测](package-dds-bridge.log) |
| `bash sim.sh stall` | 在仿真 POLICY 阶段注入 0.5 s 卡顿，约 51 ms 后进入 DAMP 并正常退出。[结果](package-stall-result.txt) |
| `bash sim.sh full` | 此次打包复测未通过完整舞段。仿真 RTF 约 0.4–0.9，部分轮次触发 LowState 超时，部分轮次触发倾角保护，桥均正常退出。[倾角中止](package-dds-full-rtf-result.txt) · [超时中止](package-dds-full-stale-result.txt) |
| PC2 安装 | ARM64 / Python 3.8 依赖包已检查，原机运行的是相同策略文件与控制器。本包的新安装入口尚未在另一台 PC2 实测。 |

逐物理步仿真和实时 DDS 仿真回答不同问题。换机时用实际结果判断，若实时仿真中止，查看 RTF 和首个异常，复验后再记录通过。
