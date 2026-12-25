#!/usr/bin/env python3
"""Validate and load one SuperMimic policy on CPU. No DDS or motor I/O."""
import argparse
import time
from pathlib import Path

import numpy as np

from supermimic.deploy.core import DeployConfig, OnnxPolicy

ROOT = Path(__file__).resolve().parent
BASELINE = ROOT / "deploy_artifacts/e24_0355000"
BASELINE_CLIP = ROOT / "deploy_artifacts/clips/shanshen_duosuomao_lean35kfs_pad2.npz"


def validate(artifacts, clip_path):
    cfg = DeployConfig.load(artifacts / "deploy_config.json")
    baseline = DeployConfig.load(BASELINE / "deploy_config.json")
    if cfg.joint_names != baseline.joint_names or not np.isclose(cfg.control_dt, 0.02, rtol=0, atol=1e-9):
        raise ValueError("Needs the baseline's exact 29-joint order and a 50 Hz policy")
    for name in (
        "default_joint_pos", "action_scale", "kp", "kd", "effort_limit",
        "joint_lower", "joint_upper", "velocity_limit",
    ):
        field = getattr(cfg, name)
        if field.shape != (29,) or not np.isfinite(field).all():
            raise ValueError(f"Invalid config field: {name}")
    if (np.any(cfg.kp <= 0) or np.any(cfg.kd < 0) or np.any(cfg.effort_limit <= 0)
            or np.any(cfg.velocity_limit <= 0) or np.any(cfg.joint_lower >= cfg.joint_upper)
            or not 0 < cfg.soft_limit_factor <= 1):
        raise ValueError("Invalid gains or joint limits")

    with np.load(clip_path, allow_pickle=False) as data:
        if data["joint_names"].tolist() != cfg.joint_names or float(data["fps"]) != 50:
            raise ValueError("Reference joint order or FPS does not match the controller")
        goal = data["goal"]
        frames = len(goal)
        for field, columns in (("goal", 68), ("joint_pos", 29), ("proj_grav", 3)):
            value = data[field]
            if value.shape != (frames, columns) or not np.isfinite(value).all():
                raise ValueError(f"Invalid clip field: {field}")
        if frames < 2:
            raise ValueError("The reference needs at least two frames")

    policy = OnnxPolicy(artifacts / "policy.onnx")
    obs = np.zeros(930, dtype=np.float32)
    times = []
    for i in range(110):
        reference = goal[np.minimum(i + np.arange(1, 11), frames - 1)].reshape(-1)
        start = time.perf_counter()
        action = policy(obs, reference)
        times.append((time.perf_counter() - start) * 1000)
        if action.shape != (29,) or not np.isfinite(action).all():
            raise ValueError("Expected 29 finite actions")
    p50, p99, maximum = np.percentile(times[10:], [50, 99, 100])
    print(f"Offline ONNX OK | 29 joints | {frames} frames | 50 Hz")
    print(f"CPU inference p50/p99/max: {p50:.2f}/{p99:.2f}/{maximum:.2f} ms")
    if maximum >= 20:
        print("At least one inference reached the 20 ms policy period. Investigate timing before deploying.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=BASELINE)
    parser.add_argument("--clip", type=Path, default=BASELINE_CLIP)
    args = parser.parse_args()
    validate(args.artifacts, args.clip)
