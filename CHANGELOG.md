# Changelog

## v0.1.0 · 2026-12-23 · Experimental

- Added a Linux SM75 patch on top of glimmer-turbo 37769c2 and llama.cpp e922afc6.
- Ported the INT4, INT8 and FP16 matrix operations, replaced asynchronous copies on Turing and selected the general CUDA path for BF16 projections.
- Added GPU Q4_K reconstruction for wide prompt batches and tree verification counters.
- Included a source installer, SHA-256 verification of model files, loopback launcher, GPU tests and reproducible performance and quality fixtures.
- Validated on one TITAN RTX 24 GiB, with 8K context and a single slot. Vision coverage is limited to synthetic images.
