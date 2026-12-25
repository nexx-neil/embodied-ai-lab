#!/usr/bin/env python3
"""Summarize a saved runner trace without robot access."""
import argparse
import json
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent


def review(run, clip, expected):
    with np.load(clip, allow_pickle=False) as data:
        final_frame = len(data["goal"]) - 1
    with np.load(run, allow_pickle=False) as data:
        meta = json.loads(data["meta"].item())
        time = data["t"]
        states = np.asarray(meta["states"])[data["state"]]
        temperatures = data["temp"]
        tilt = data["tilt_err"]
    events = [event["msg"] for event in meta["events"]]
    complete = any(re.search(rf"POLICY -> STANDBY_POST .*done at frame {final_frame}(?!\d)", event)
                   for event in events)
    bridge = meta["bridge"]
    bridge_ok = (bridge.get("returncode") == 0 and not bridge.get("n_pub_fail")
                 and not bridge.get("bad") and not meta["ring_lost"])
    print(f"Expected final frame: {final_frame}; completed: {complete}")
    print(f"DAMP: {meta['damp_reason']}; clean bridge exit: {bridge_ok}")
    print(f"Bridge LowCmd {bridge.get('n_pub')}, failed {bridge.get('n_pub_fail')}, "
          f"watchdog {bridge.get('wd_fired')}; CRC {meta['n_crc_bad']}; ring lost {meta['ring_lost']}")
    for name in ("HOLD", "STANDBY_PRE", "POLICY", "STANDBY_POST"):
        mask = states == name
        if not np.any(mask):
            continue
        samples = tilt[mask]
        error = np.degrees(np.nanmax(samples)) if np.isfinite(samples).any() else float("nan")
        print(f"{name}: {np.ptp(time[mask]):.2f} s, max ref-tilt {error:.2f} deg, "
              f"max temp {temperatures[mask].max():.0f} C")

    if expected == "full":
        passed = complete and bridge_ok and meta["damp_reason"] == "auto-sequence finished" and not bridge.get("wd_fired")
    elif expected == "stall":
        passed = (not complete and bridge_ok and "main loop stalled:" in (meta["damp_reason"] or "")
                  and np.any(states == "POLICY"))
    else:
        passed = complete and bridge_ok and meta["damp_reason"] == "remote L2+B"
    print(f"{expected}: {'PASS' if passed else 'CHECK LOGS'}")
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--clip", type=Path,
                        default=ROOT / "deploy_artifacts/clips/shanshen_duosuomao_lean35kfs_pad2.npz")
    parser.add_argument("--expect", choices=("full", "stall", "real"), default="real")
    args = parser.parse_args()
    raise SystemExit(0 if review(args.run, args.clip, args.expect) else 1)
