"""在同一段普通闪身步上对比 e11c 和 e13i。默认评测，--video 从保存的轨迹生成回放。"""

import argparse
import csv
import json
import os
import sys

import numpy as np
from matplotlib.figure import Figure

from exp002 import REPO, ROOT, tracking_errors

OUTPUT = ROOT / "outputs/exp002"
CLIP = OUTPUT / "motions/shanshenbu.npz"
MODELS = {"e11c": "e11c_0220000", "e13i": "e13i_0291000"}
sys.path.insert(0, str(REPO))
os.environ.setdefault("MUJOCO_GL", "egl")


def reference():
    from supermimic.data.motion_convert import G1_JOINT_NAMES

    with np.load(CLIP) as clip:
        fps = clip["fps"].item()
        if fps != 50 or list(clip["joint_names"]) != list(G1_JOINT_NAMES):
            raise ValueError("请检查动作采样频率或关节顺序")
        pelvis = list(clip["body_names"]).index("pelvis")
        poses = np.column_stack([clip["body_pos_w"][:, pelvis], clip["body_quat_w"][:, pelvis],
                                 clip["joint_pos"]])
    if not np.isfinite(poses).all() or poses.shape != (359, 36):
        raise ValueError("普通闪身步应为 359 帧，每帧 3 个位置量、4 个四元数分量和 29 个关节角")
    return poses, fps


def measure(robot, target):
    def joints_and_pelvis(poses):
        return np.column_stack([poses[:, 7:], poses[:, :3]])

    angles, distance = tracking_errors(joints_and_pelvis(robot[1:]), joints_and_pelvis(target))
    return angles.mean(axis=1), distance


def evaluate(label, model, target):
    from scripts.eval_benchmark import main as benchmark
    from scripts.render_video import rollout

    weights = REPO / "deploy_artifacts" / model / f"ckpt_{model}.pt"
    output = OUTPUT / f"{label}_benchmark.json"
    print(f"\n[{label}] 项目基准评测", flush=True)
    benchmark(ckpt=weights, npz_dir=CLIP.parent, clips=[CLIP.stem], num_envs=1, out=output)
    result = json.loads(output.read_text())["clips"][0]
    if result["name"] != CLIP.stem or result["frames"] != len(target):
        raise ValueError("基准评测使用的动作与预期不符")
    print(f"[{label}] 同条件重新仿真，保存逐帧轨迹", flush=True)
    trace, = rollout(weights, [str(CLIP)], len(target), "cuda:0")
    robot = trace["robot_q"]
    if trace["fail_step"] != result["fail_step"] or len(robot) != result["steps"]:
        raise RuntimeError(f"{label} 两轮终止情况不一致，请核查日志后再比较")
    np.savez_compressed(OUTPUT / f"{label}_replay.npz", robot_q=robot, ref_q=target[:len(robot)])
    return result, robot


def compare(runs, target, fps):
    common = min(len(robot) for result, robot in runs.values())
    print("\n模型    完成步数    失败    归一化回报    骨盆倾斜均值    峰值")
    for label, (result, robot) in runs.items():
        print(f"{label}    {result['steps']}/{len(target)}      {int(result['failed'])}       "
              f"{result['norm_return']:.4f}        {result['tilt_mean_deg']:.2f}°        "
              f"{result['tilt_max_deg']:.2f}°")
    if any(result["failed"] for result, robot in runs.values()):
        print("存在提前失败，优先比较完成情况。逐帧误差只比较共同有效时段。")
    if common < 2:
        raise RuntimeError("无共同有效时刻，无法比较物理误差")
    time = np.arange(1, common) / fps
    columns = {"time_s": time}
    figure = Figure(figsize=(10, 6), layout="constrained")
    axes = figure.subplots(2, 1, sharex=True)
    print(f"\n共同有效时刻 {common-1} 个（0.02–{time[-1]:.2f} s），不含初始化和自动重置")
    for (label, (result, robot)), color in zip(runs.items(), ["#185da6", "#ca520c"]):
        mae, distance = measure(robot[:common], target[:common])
        columns[f"{label}_mae_deg"] = mae
        columns[f"{label}_pelvis_cm"] = distance
        print(f"{label}    29关节 MAE {mae.mean():.2f}°    骨盆三维平均距离 {distance.mean():.2f} cm")
        for axis, values in zip(axes, (mae, distance)):
            axis.plot(time, values, label=f"{label}   mean {values.mean():.2f}", color=color)
    for axis, title in zip(axes, ("29-joint MAE (deg)", "Pelvis 3D error (cm)")):
        axis.set_title(title, loc="left")
        axis.set_ylim(bottom=0)
        axis.grid(alpha=0.2)
        axis.legend(ncol=2)
    axes[-1].set_xlabel("Time (s)")
    figure.savefig(OUTPUT / "comparison.png", dpi=150)
    with (OUTPUT / "comparison.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns.keys())
        writer.writerows(zip(*columns.values()))
    print("结果目录", OUTPUT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", action="store_true", help="只渲染回放，不重复推理")
    args = parser.parse_args()
    if args.video:
        from scripts.render_video import build_scene, render

        scene = build_scene(800, 448)
        for label in MODELS:
            with np.load(OUTPUT / f"{label}_replay.npz") as trace:
                render(dict(trace), scene, OUTPUT / f"{label}.mp4", 800, 448, 25)
        print("回放目录", OUTPUT)
        return
    if os.getenv("SM_WAIST_COUPLING") or os.getenv("SM_WAIST_ROLL"):
        raise RuntimeError("检测到腰部参数覆盖，请在无覆盖的训练终端运行")
    target, fps = reference()
    runs = {label: evaluate(label, model, target) for label, model in MODELS.items()}
    compare(runs, target, fps)


if __name__ == "__main__":
    main()
