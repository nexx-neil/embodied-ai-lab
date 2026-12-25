#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")"
root=$PWD
profile=${1:-}
case "$profile" in
    pc2) expected_arch=aarch64; expected_python=3.8 ;;
    sim) expected_arch=x86_64; expected_python=3.10 ;;
    *) echo 'Usage: bash setup.sh pc2|sim' >&2; exit 2 ;;
esac
system_python=/usr/bin/python3
unset PYTHONHOME PYTHONPATH LD_LIBRARY_PATH
actual_python=$("$system_python" -c 'import sys; print("%d.%d" % sys.version_info[:2])')
if [[ $(uname -m) != "$expected_arch" || $actual_python != "$expected_python" ]]; then
    echo "$profile requires $expected_arch and Python $expected_python. Found $(uname -m), Python $actual_python." >&2
    exit 1
fi
for tool in cmake gcc g++ make sha256sum flock; do
    command -v "$tool" >/dev/null || { echo "Missing $tool. See README.md." >&2; exit 1; }
done
umask 077
mkdir -p .runtime
exec 9>.runtime/setup.lock
flock -n 9 || { echo 'Setup is already running.' >&2; exit 1; }
sha256sum --quiet -c MANIFEST.sha256
if [[ -f .runtime/ready ]]; then
    [[ $(<.runtime/ready) == "$profile" ]]
    source ./runtime.sh
    python check-policy.py
    exit
fi

if [[ ! -f .runtime/cyclonedds-src/cyclonedds/CMakeLists.txt ]]; then
    mkdir -p .runtime/cyclonedds-src
    tar -xzf deps/cyclonedds-0.10.5.tar.gz -C .runtime/cyclonedds-src
fi
export CYCLONEDDS_HOME="$root/.runtime/cyclonedds"
cmake -S .runtime/cyclonedds-src/cyclonedds -B .runtime/cyclonedds-build \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$CYCLONEDDS_HOME" -DCMAKE_INSTALL_LIBDIR=lib \
    -DBUILD_TESTING=OFF -DBUILD_EXAMPLES=OFF -DBUILD_DDSPERF=OFF \
    -DENABLE_SHM=OFF -DENABLE_SECURITY=ON -DENABLE_SSL=AUTO
cmake --build .runtime/cyclonedds-build --parallel "${BUILD_JOBS:-2}"
cmake --install .runtime/cyclonedds-build

"$system_python" -m venv .runtime/venv
py=$root/.runtime/venv/bin/python
export LD_LIBRARY_PATH="$CYCLONEDDS_HOME/lib"
export PYTHONPATH="$root/src:$root/vendor/unitree_sdk2_python"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
unset PYTHONHOME PIP_PREFIX PIP_TARGET PIP_USER
export PIP_CONFIG_FILE=/dev/null
unset CYCLONEDDS_URI SM_BRIDGE_HOME
if [[ "$profile" == pc2 ]]; then
    "$py" -m pip --disable-pip-version-check install --no-index --no-deps deps/pc2/*.whl
    "$py" -m pip --disable-pip-version-check install --no-index --no-deps --no-build-isolation deps/cyclonedds-0.10.2.tar.gz
    mkdir -p .runtime/tmux
    dpkg-deb -x deps/pc2/tmux_3.0a-2ubuntu0.4_arm64.deb .runtime/tmux
    .runtime/tmux/usr/bin/tmux -V
else
    "$py" -m pip --disable-pip-version-check install --no-index --find-links deps/sim --only-binary=:all: -r deps/sim-requirements.txt
    "$py" -m pip --disable-pip-version-check install --no-index --no-deps --no-build-isolation deps/cyclonedds-0.10.2.tar.gz
fi
"$py" -m pip check

# Use the original bridge build and the bundled Unitree SDK for this architecture.
bash scripts/deploy/bridge/build.sh "$root/unitree_sdk2"
"$py" -c 'import cyclonedds; from unitree_sdk2py.core.channel import ChannelSubscriber'
"$py" -B check-policy.py
printf '%s\n' "$profile" > .runtime/ready
printf 'Ready: %s. Offline policy check complete.\n' "$profile"
