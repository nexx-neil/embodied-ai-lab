"""离线实验 001：用 MuJoCo Warp 的执行记录检验 SuperMimic 动力学预测。"""

import argparse
import csv
from pathlib import Path, PosixPath

import torch
from matplotlib.figure import Figure

from supermimic.envs import SuperMimicEnvCfgArgs, make_env
from supermimic.policy.nets import Policy, PolicyCfg
from supermimic.world_model.state_spec import StateSpecCfg
from supermimic.world_model.world_model import WorldModel, WorldModelCfg


ROOT = Path(__file__).resolve().parent
REPO = ROOT / "SuperMimic-Repro-Sim2Real"
CHECKPOINT = REPO / "deploy_artifacts/ckpts/e24_0355000.pt"
CLIP = REPO / "data/npz/lean35kfs_only/shanshen_duosuomao_lean35kfs_pad2.npz"
DEVICE = "cuda:0"


def load_models():
    with torch.serialization.safe_globals([PosixPath]):
        saved = torch.load(CHECKPOINT, map_location="cpu", weights_only=True)
    config = saved["config"]
    policy = Policy(PolicyCfg(**config["policy"]))
    policy.load_state_dict(saved["policy"])
    params = config["world_model"].copy()
    params["state_spec"] = StateSpecCfg(**params["state_spec"])
    model = WorldModel(WorldModelCfg(**params), heads=None, device=DEVICE)
    model.load_state_dict(saved["wm"])
    return policy.to(DEVICE).eval(), model.eval(), config["env"]


def simulate(policy, settings, steps, windows, dt):
    """从同一段舞蹈的不同帧启动仿真，保留没有跨越重置的完整窗口。"""
    args = SuperMimicEnvCfgArgs(
        npz_files=[str(CLIP)], num_envs=windows, seed=0, sampling_mode="start",
        action_noise_std=0.0, obs_noise=False, reset_noise=False, domain_randomization=False,
        waist_coupling=settings["waist_coupling"], waist_roll_range=settings["waist_roll_range"],
        waist_coupling_k=settings["waist_coupling_k"], waist_coupling_c=settings["waist_coupling_c"],
        record_transitions=True, replay_capacity=2 * steps + 2,
    )
    env = make_env(args, device=DEVICE)
    try:
        if abs(env.step_dt - dt) > 1e-7:
            raise ValueError("仿真步长与模型步长不匹配")
        motion = env.command_manager.get_term("motion")
        last_start = int(motion.library.clip_last[0]) - 101
        motion.forced_frame[:] = torch.linspace(0, last_start, windows, device=DEVICE).round().long()
        obs, _ = env.reset()
        recorder = env.recorder_manager.get_term("replay")
        states = [recorder.state_io.read()]
        context = recorder.ctx.read().clone()
        actions = []
        valid = torch.ones(windows, dtype=torch.bool, device=DEVICE)
        for _ in range(steps):
            action = policy(obs["policy"], obs["goal"])
            obs, _, terminated, timeout, _ = env.step(action)
            valid &= ~(terminated | timeout)
            actions.append(recorder.action_term.executed_raw.clone())
            states.append(recorder.state_io.read())
        if not valid.any():
            raise RuntimeError("没有完整的仿真窗口，请缩短 --steps")
        return torch.stack(states)[:, valid], torch.stack(actions)[:, valid], context[valid]
    finally:
        env.close()


def evaluate(model, states, actions, context):
    """只在起点给模型仿真状态，后续不把仿真结果喂回模型。"""
    initial = states[0]
    prediction = initial
    rows = []
    for step, action in enumerate(actions, start=1):
        prediction = model.step(prediction, action, context)
        target = states[step]
        seconds = step * model.spec.dt
        joint_error = prediction[:, 7:36] - target[:, 7:36]
        baseline = initial[:, 7:36] + initial[:, 42:71] * seconds
        pelvis_error = prediction[:, :3] - target[:, :3]
        rows.append({
            "step": step,
            "ms": round(seconds * 1000),
            "joint_mae_deg": torch.rad2deg(joint_error.abs()).mean().item(),
            "constant_velocity_mae_deg": torch.rad2deg((baseline - target[:, 7:36]).abs()).mean().item(),
            "pelvis_mean_distance_mm": pelvis_error.norm(dim=-1).mean().item() * 1000,
        })
    if not torch.isfinite(prediction).all():
        raise RuntimeError("世界模型产生了非有限值，请缩短预测窗口检查")
    return rows


def report(rows, count, windows):
    output = ROOT / "outputs" / "exp001" / f"{windows}x{len(rows)}"
    output.mkdir(parents=True, exist_ok=True)
    with (output / "errors.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"完整窗口：{count}/{windows}，每步 20 ms；角度误差为 29 个关节的平均绝对误差")
    print("步数   时间     世界模型      匀速基线      骨盆位置误差")
    for row in rows:
        if row["step"] in (1, 5, 10, 20, len(rows)):
            print("{step:4} {ms:5} ms {joint_mae_deg:9.3f}° {constant_velocity_mae_deg:12.3f}°"
                  " {pelvis_mean_distance_mm:12.2f} mm".format(**row))
    figure = Figure(figsize=(10, 4), layout="constrained")
    joints, pelvis = figure.subplots(1, 2)
    times = [row["ms"] for row in rows]
    joints.plot(times, [row["joint_mae_deg"] for row in rows], ".-", label="World model")
    joints.plot(times, [row["constant_velocity_mae_deg"] for row in rows], ".--", label="Constant velocity")
    joints.legend()
    joints.set_ylabel("Joint MAE (degrees)")
    pelvis.plot(times, [row["pelvis_mean_distance_mm"] for row in rows], ".-", color="teal")
    pelvis.set_ylabel("Mean pelvis position error (mm)")
    for axis in (joints, pelvis):
        axis.set_xlabel("Prediction horizon (ms)")
        axis.grid(alpha=0.2)
        axis.set_ylim(bottom=0)
    figure.suptitle(f"SuperMimic vs MuJoCo Warp  |  e24_0355000  |  {count}/{windows} complete windows")
    figure.savefig(output / "errors.png", dpi=150)
    print(f"结果：{output}")


@torch.no_grad()
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=20, help="连续预测步数，1 到 100")
    parser.add_argument("--windows", type=int, default=32, help="并行起点数，1 到 128")
    args = parser.parse_args()
    if not 1 <= args.steps <= 100 or not 1 <= args.windows <= 128:
        parser.error("要求 1 ≤ steps ≤ 100，1 ≤ windows ≤ 128")
    if not torch.cuda.is_available():
        parser.error("未找到 CUDA，请检查训练环境及显卡")
    print("[1/3] 加载策略和世界模型：", CHECKPOINT.name)
    policy, model, settings = load_models()
    print("[2/3] 运行 MuJoCo Warp 仿真：", CLIP.name)
    states, actions, context = simulate(policy, settings, args.steps, args.windows, model.spec.dt)
    print("[3/3] 使用相同动作序列，进行开环预测")
    report(evaluate(model, states, actions, context), states.shape[1], args.windows)


if __name__ == "__main__":
    main()
