#!/usr/bin/env bash
# Source only after setup.sh has finished. Relative paths are from the bundle.
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if [[ ! -s "$root/.runtime/ready" ]]; then
    echo 'Run bash setup.sh pc2 or bash setup.sh sim first.' >&2
    return 1
fi
profile=$(<"$root/.runtime/ready")
export G1_DEPLOY_HOME="$root" CYCLONEDDS_HOME="$root/.runtime/cyclonedds"
export PATH="$root/.runtime/venv/bin:$PATH"
export LD_LIBRARY_PATH="$CYCLONEDDS_HOME/lib"
export PYTHONPATH="$root/src:$root/vendor/unitree_sdk2_python"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
unset CYCLONEDDS_URI SM_BRIDGE_HOME
