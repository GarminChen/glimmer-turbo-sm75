# Changelog

## v0.2.0 · 2026-12-25 · Experimental

- Process eligible SM75 prompt matrices directly from packed Q4_U weights and share an activation conversion across up to four projections. Text prefill defaults to 8-bit activations. Decode keeps its existing 12-bit default.
- Add `GLIMMER_PREFILL_MODE=8|12|mixed|legacy`. Preserve the legacy path for vision and allow the previous checkpoint behavior to be selected explicitly.
- Skip snapshots when the request disables prompt reuse. Keep an end checkpoint for short cacheable conversations without a second split at the user message.
- Add multi-projection CUDA tests, cache checks, paired timings for 226 tasks and a [prefill replay guide](benchmarks/prefill/README.md). On one TITAN RTX, four tasks switched to pass and two to fail.
- Keep the v0.1.0 upstream revisions and model hashes. Install in a new directory when upgrading and reuse existing weights via `MODELS`.

## v0.1.0 · 2026-12-23 · Experimental

- Added a Linux SM75 patch on top of glimmer-turbo 37769c2 and llama.cpp e922afc6.
- Ported the INT4, INT8 and FP16 matrix operations, replaced asynchronous copies on Turing and selected the general CUDA path for BF16 projections.
- Added GPU Q4_K reconstruction for wide prompt batches and tree verification counters.
- Included a source installer, SHA-256 verification of model files, loopback launcher, GPU tests and reproducible performance and quality fixtures.
- Validated on one TITAN RTX 24 GiB, with 8K context and a single slot. Vision coverage is limited to synthetic images.
