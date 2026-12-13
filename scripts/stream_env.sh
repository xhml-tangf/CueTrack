# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
# Source in WSL from the project root. Select before importing torch or ONNX Runtime.
runtime=${1:-stream}
source "$HOME/.venvs/cuetrack-$runtime/bin/activate"
base=$(python -c 'import sys;print(sys.base_prefix)')
libs=$(python -c 'import sys,glob,os;print(":".join(x for p in sys.path for x in glob.glob(os.path.join(p,"nvidia","*","lib"))))')
export LD_LIBRARY_PATH="$HOME/.venvs/cuetrack-r2-lib:$base/lib:$libs:/usr/lib/wsl/lib:${LD_LIBRARY_PATH:-}"
export PYTHONPATH="$PWD/src:$PWD:$PWD/results/stream/r2:$PWD/results/stream/x2"
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
export OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=4
