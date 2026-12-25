#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")"
source ./runtime.sh
[[ $profile == pc2 ]] || { echo 'This entry point requires the PC2 setup.' >&2; exit 1; }
tmux="$root/.runtime/tmux/usr/bin/tmux"
socket=( -L g1-pc2-deploy )
session=g1-e24
iface=eth0
command=${1:-check}
[[ $# -le 2 ]] || exit 2

run_controller() {
    local stage=$1
    shift
    local -a extra=()
    if [[ $stage == air ]]; then extra=(--no-policy); fi
    ip -4 -o addr show dev "$iface" scope global | grep -qF '192.168.123.' ||
        { echo "No robot subnet IPv4 address on $iface." >&2; exit 1; }
    sha256sum --quiet -c MANIFEST.sha256
    mkdir -p deploy_logs/v21
    exec python -u scripts/deploy/bridge/e24_pc2_v21.py \
        --iface "$iface" --domain 0 --stage "$stage" --allow-ssh --require-check-mode \
        --artifacts deploy_artifacts/e24_0355000 \
        --clip deploy_artifacts/clips/shanshen_duosuomao_lean35kfs_pad2.npz \
        --log-dir deploy_logs/v21 "${extra[@]}" "$@"
}

case "$command" in
    check)
        run_controller ground --preflight-only
        ;;
    status)
        "$tmux" "${socket[@]}" display-message -pt "$session" 'session=#{session_name} exited=#{pane_dead}'
        "$tmux" "${socket[@]}" capture-pane -pJt "$session" -S -120 | tail -n 12
        ;;
    attach)
        exec "$tmux" "${socket[@]}" attach-session -t "=$session"
        ;;
    run)
        stage=${2:-}
        case "$stage" in air|feet|ground) ;; *) echo 'Specify air, feet or ground.' >&2; exit 2 ;; esac
        if "$tmux" "${socket[@]}" has-session -t "=$session" 2>/dev/null; then
            if [[ $("$tmux" "${socket[@]}" display-message -pt "$session" '#{pane_dead}') != 1 ]]; then
                echo 'A session is already active. Use bash pc2.sh attach.' >&2
                exit 1
            fi
            "$tmux" "${socket[@]}" kill-session -t "=$session"
        fi
        printf -v pane_command '%q ' bash "$root/pc2.sh" run-in-pane "$stage"
        "$tmux" -f /dev/null "${socket[@]}" new-session -d -s "$session" -x 132 -y 38 -c "$root" "$pane_command" \; \
            set-option -t "$session" remain-on-exit on
        exec "$tmux" "${socket[@]}" attach-session -t "=$session"
        ;;
    run-in-pane)
        stage=${2:-}
        case "$stage" in air|feet|ground) ;; *) exit 2 ;; esac
        [[ -n ${TMUX:-} && -t 0 && -t 1 ]] || { echo 'Use bash pc2.sh run air|feet|ground.' >&2; exit 1; }
        exec 9>.runtime/controller.lock
        flock -n 9 || { echo 'The controller is already running.' >&2; exit 1; }
        run_controller "$stage"
        ;;
    *)
        echo 'Usage: bash pc2.sh check | run air|feet|ground | attach | status' >&2
        exit 2
        ;;
esac
