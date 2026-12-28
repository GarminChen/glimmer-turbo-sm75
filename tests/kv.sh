#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
"${NVCC:-nvcc}" -O3 -std=c++17 -arch=sm_75 -ccbin="$(command -v "${CXX:-g++-12}")" --use_fast_math \
    -Illama.cpp/ggml/src/ggml-cuda -Illama.cpp/ggml/src -Illama.cpp/src -Illama.cpp/ggml/include \
    tests/test-kv.cu -o build/test-kv
./build/test-kv
