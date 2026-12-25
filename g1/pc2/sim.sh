#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")"
source ./runtime.sh
[[ $profile == sim ]] || { echo 'Run bash setup.sh sim on a Linux workstation.' >&2; exit 1; }

mode=${1:-full}
case "$mode" in
    standby)
        [[ $# == 1 ]] || exit 2
        exec python -u scripts/deploy/sim2sim.py --cmd standby --ckpt e24_0355000 \
            --clips shanshen_duosuomao_lean35kfs_pad2 --tag "package_$(date +%Y%m%d_%H%M%S)" \
            --imu-model --waist-coupling --waist-roll-range 0.72 --waist-roll-damping 1.8 \
            --standby-profiles ground --standby-lat 0 --standby-kps 1 --standby-mass 0 --standby-fric 1 \
            --standby-pre-s 6 --standby-post-s 10 --workers 1
        ;;
    full|stall|bridge) ;;
    *) echo 'Usage: bash sim.sh standby|full|stall|bridge [ARTIFACTS CLIP_NPZ]' >&2; exit 2 ;;
esac
if [[ ${2:-} != inside ]]; then
    [[ $# -le 1 || $# == 3 && $mode != bridge ]] || exit 2
    runner=scripts/deploy/bridge/e24_pc2_v21.py
    if [[ $# == 3 ]]; then runner=scripts/deploy/bridge/g1_runner_bridge.py; fi
    artifacts=$(realpath -e "${2:-deploy_artifacts/e24_0355000}")
    clip=$(realpath -e "${3:-deploy_artifacts/clips/shanshen_duosuomao_lean35kfs_pad2.npz}")
    for path in "$root" "$artifacts" "$clip"; do
        [[ $path != /tmp && $path != /tmp/* ]] ||
            { echo 'Use a working directory outside /tmp. The isolated run mounts a private /tmp.' >&2; exit 1; }
    done
    mkdir -p deploy_logs/sim
    out=$(mktemp -d "$root/deploy_logs/sim/$mode-XXXXXXXX")
    echo "$out"
    exec unshare --user --map-root-user --net --mount --pid --fork --kill-child \
        env -i HOME="$HOME" PATH=/usr/bin:/bin LANG=C.UTF-8 bash "$root/sim.sh" "$mode" inside "$artifacts" "$clip" "$out" "$runner"
fi

# Fail before any DDS publisher starts if the namespace contains anything besides lo.
[[ $$ == 1 && $(ip -o link show | awk -F ': ' '{print $2}') == lo ]] ||
    { echo 'Network/PID isolation is required. No simulation started.' >&2; exit 1; }
ip link set lo up
mount -t tmpfs -o size=32m tmpfs /dev/shm
mount -t tmpfs -o size=64m tmpfs /tmp
artifacts=$3 clip=$4 out=$5 runner=$6
if [[ $mode == bridge ]]; then
    timeout -k 3s 30s python -u scripts/deploy/bridge/test_bridge.py | tee "$out/bridge-test.log"
    grep -q '^ALL PASS$' "$out/bridge-test.log"
    exit
fi

python check-policy.py --artifacts "$artifacts" --clip "$clip" | tee "$out/offline.log"
# The 1 ms simulator uses real-time pacing and writes its samples at normal exit.
# Keep the upstream simulator source and generate this variant only for this run.
python - <<'PY'
from pathlib import Path
source = Path("scripts/deploy/sim_g1_mujoco.py").read_text()
changes = (
    ("band_on_prev = None\nwhile True:", "band_on_prev = None\ndeadline = t_start\nwhile True:"),
    ("    rem = m.opt.timestep - (time.perf_counter() - t0)",
     "    deadline = max(deadline + m.opt.timestep, t0 + 0.5 * m.opt.timestep)\n    rem = deadline - time.perf_counter()"),
    ("next_status, next_save, steps = args.status_every, 1.0, 0",
     "next_status, next_save, steps = args.status_every, float('inf'), 0"),
)
for old, new in changes:
    if source.count(old) != 1:
        raise SystemExit("Unexpected simulator source version")
    source = source.replace(old, new)
Path("/tmp/g1_sim_paced.py").write_text(source)
PY

# Help the generated simulator find g1_common.py while it lives in the private /tmp.
PYTHONPATH="$PYTHONPATH:$root/scripts/deploy" python -u /tmp/g1_sim_paced.py --iface lo --domain 1 \
    --dt 0.001 --band-file "$out/band" --log "$out/sim.npz" --log-tau >"$out/sim.log" 2>&1 &
sim=$!
trap 'kill -TERM "$sim" 2>/dev/null || true; wait "$sim" 2>/dev/null || true' EXIT
for i in {1..100}; do
    if grep -q 'physics frozen until first rt/lowcmd' "$out/sim.log"; then break; fi
    kill -0 "$sim" 2>/dev/null || { tail -n 30 "$out/sim.log"; exit 1; }
    sleep 0.1
done
grep -q 'physics frozen until first rt/lowcmd' "$out/sim.log"
extra=()
if [[ $mode == stall ]]; then extra=(--sim-stall-at-s 2 --sim-stall-s 0.5); fi
timeout -k 4s 90s python -u "$runner" --iface lo --domain 1 --sim --stage ground \
    --artifacts "$artifacts" --clip "$clip" --log-dir "$out" --sim-band-file "$out/band" \
    --stand-arm-kd 10 --auto-sequence --auto-standby-s 12 --auto-end-hold-s 10 \
    "${extra[@]}" >"$out/runner.log" 2>&1 || { tail -n 24 "$out/runner.log"; exit 1; }
kill -TERM "$sim"
wait "$sim"
trap - EXIT
grep -E 'STATE:|DAMP:|SHUTDOWN:' "$out/runner.log"
python review-run.py "$out"/run_*.npz --clip "$clip" --expect "$mode" | tee "$out/result.txt"
