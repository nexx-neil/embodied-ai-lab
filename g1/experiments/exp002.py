"""Exp002：在本地 MuJoCo Warp 中将 e24 的仿真状态与同一时刻的参考帧对齐。"""

import csv
from pathlib import Path

import numpy as np
from matplotlib.figure import Figure


ROOT = Path(__file__).resolve().parent
REPO = ROOT / "SuperMimic-Repro-Sim2Real"
CHECKPOINT = REPO / "deploy_artifacts/ckpts/e24_0355000.pt"
CLIP = REPO / "data/npz/lean35kfs_only/shanshen_duosuomao_lean35kfs_pad2.npz"
OUTPUT = ROOT / "outputs/exp002/e24_tracking"


def simulate(names, frames, fps):
    import torch
    from supermimic.deploy.waist_coupling import env_args, resolve_coupling
    from supermimic.deploy.waist_roll import resolve_range
    from supermimic.envs import SuperMimicEnvCfgArgs, make_env
    from supermimic.eval.benchmark import load_policy_from_checkpoint

    policy, config = load_policy_from_checkpoint(CHECKPOINT, "cuda:0")
    settings = config["env"]
    args = SuperMimicEnvCfgArgs(
        npz_files=[str(CLIP)], num_envs=1, seed=0, sampling_mode="start",
        future_frames=settings["future_frames"], anchor_obs=settings.get("anchor_obs", False),
        action_noise_std=0.0, obs_noise=False, reset_noise=False, domain_randomization=False,
        episode_length_s=1e5, record_transitions=False, waist_roll_range=resolve_range(settings),
        **env_args(resolve_coupling(settings)),
    )
    env = make_env(args, device="cuda:0")
    try:
        motion = env.command_manager.get_term("motion")
        if list(motion.robot.joint_names) != names or not np.isclose(env.step_dt * fps, 1):
            raise ValueError("关节顺序或采样频率与参考文件不一致")
        motion.forced_frame[:] = motion.library.clip_start[0]
        observations, _ = env.reset()
        states = []
        with torch.no_grad():
            for step in range(1, frames):
                action = policy(observations["policy"], observations["goal"])
                observations, _, terminated, timeout, _ = env.step(action)
                if bool((terminated | timeout)[0]):
                    raise RuntimeError(f"第 {step} 步提前重置，停止评测，避免混入新回合")
                pelvis = motion.robot_root_pos_w - env.scene.env_origins
                states.append(torch.cat([motion.robot_joint_pos[0], pelvis[0]]))
        return torch.stack(states).cpu().numpy()
    finally:
        env.close()


def tracking_errors(actual, target):
    """第 k 步的状态对应第 k 帧。第 0 帧只用于初始化，排除回合末尾的自动重置。"""
    if target.shape[1] != 32 or actual.shape != target[1:].shape:
        raise ValueError("需要 29 个关节、3 个骨盆坐标，且两条轨迹时间一致")
    delta = actual - target[1:]
    if not np.isfinite(delta).all():
        raise ValueError("检测到非有限状态")
    angles = np.abs(np.rad2deg(delta[:, :29]))
    pelvis = np.linalg.norm(delta[:, 29:], axis=1) * 100
    return angles, pelvis


def report(names, fps, angles, pelvis, output):
    output.mkdir(parents=True, exist_ok=True)
    seconds = np.arange(1, len(angles) + 1) / fps
    frame_mae = angles.mean(axis=1)
    joint_mae = angles.mean(axis=0)
    ranking = np.argsort(-joint_mae)
    peak_frame, peak_joint = np.unravel_index(angles.argmax(), angles.shape)
    print(f"有效时刻 {len(seconds)}，采样 {fps:g} Hz，末帧 {seconds[-1]:.2f} s")
    print(f"29 关节 MAE {frame_mae.mean():.2f}°，最差一帧 {frame_mae.max():.2f}° @ {seconds[frame_mae.argmax()]:.2f} s")
    print(f"骨盆三维距离平均 {pelvis.mean():.2f} cm，最大 {pelvis.max():.2f} cm @ {seconds[pelvis.argmax()]:.2f} s")
    print(f"单关节瞬时最大 {names[peak_joint]} {angles.max():.2f}° @ {seconds[peak_frame]:.2f} s")
    print("全段平均绝对误差最大的 5 个关节")
    for index in ranking[:5]:
        print(f"  {names[index]:30} {joint_mae[index]:6.2f}°")
    with (output / "errors.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["time_s", "mae_deg", "pelvis_3d_cm", *[name + "_abs_deg" for name in names]])
        writer.writerows(np.column_stack([seconds, frame_mae, pelvis, angles]))
    figure = Figure(figsize=(11, 7), layout="constrained")
    axes = figure.subplots(3, 1, sharex=True)
    for axis, values, label, color in zip(
        axes, [frame_mae, pelvis, angles[:, ranking[0]]],
        ["29-joint MAE (deg)", "Pelvis distance (cm)", f"{names[ranking[0]]} |error| (deg)"],
        ["#2266af", "#008578", "#b4551c"],
    ):
        peak = values.argmax()
        axis.plot(seconds, values, color=color, linewidth=1.3)
        axis.scatter(seconds[peak], values[peak], color=color)
        axis.set_title(f"{label}   /   peak {values[peak]:.2f} at {seconds[peak]:.2f} s", loc="left")
        axis.set_ylim(bottom=0)
        axis.grid(alpha=0.2)
    axes[-1].set_xlabel("Time (s)")
    figure.savefig(output / "errors.png", dpi=150)
    print("结果目录", output)


def main():
    with np.load(CLIP) as clip:
        names = clip["joint_names"].tolist()
        fps = clip["fps"].item()
        pelvis_index = clip["body_names"].tolist().index("pelvis")
        target = np.column_stack([clip["joint_pos"], clip["body_pos_w"][:, pelvis_index]])
    actual = simulate(names, len(target), fps)
    angles, pelvis = tracking_errors(actual, target)
    report(names, fps, angles, pelvis, OUTPUT)


if __name__ == "__main__":
    main()
