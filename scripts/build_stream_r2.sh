# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
# Rebuild the CPU backend and Python extension for the local CPU/ABI.
set -e
source scripts/stream_env.sh r2
lib="$HOME/.venvs/cuetrack-r2-lib"
mkdir -p "$lib"
src=$(realpath results/stream/build/llama.cpp-ad6c66839af3c5646fba8c6c2e2087a1e4e38948)
backend=results/stream/r2/r2t2_llama
cp "$backend"/bin/*.so "$lib/"
for f in "$lib"/*.so; do ln -sf "$f" "$f.0"; done
cmake -S "$src" -B "$lib/cpu-build" -DGGML_NATIVE=ON -DGGML_CUDA=OFF -DGGML_AVX512=OFF -DBUILD_SHARED_LIBS=ON -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_TOOLS=OFF -DLLAMA_BUILD_SERVER=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build "$lib/cpu-build" --target ggml-cpu -j6
cp -L "$lib/cpu-build/bin/libggml-cpu.so" "$lib/libggml-cpu.so"
ext=$(python -c 'import sysconfig;print(sysconfig.get_config_var("EXT_SUFFIX"))')
g++ -std=c++17 -O2 -shared -fPIC $(python -m pybind11 --includes) -I"$src"/include -I"$src"/ggml/include -I"$src"/tools/mtmd -I"$src"/common -I"$src"/vendor "$backend"/native_ext.cpp -L"$lib" -lmtmd -lllama -lggml -lggml-base -Wl,-rpath,"$lib" -o "$backend/native/qwen3asr_native$ext"
