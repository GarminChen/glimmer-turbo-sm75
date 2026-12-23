# glimmer-turbo-sm75

[한국어](README.ko.md) · [Benchmarks](benchmarks/README.md) · [CUDA changes](docs/architecture.md) · [Changelog](CHANGELOG.md)

Run **Muse Glimmer 1.5 30B INT4 with DFlash2 on a single NVIDIA TITAN RTX**. This is an unofficial Linux port of [glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo) for Turing (SM 7.5). It builds a local OpenAI-compatible llama.cpp server.

**Experimental v0.1.0.** Tested on one 24 GiB TITAN RTX at 8,192 tokens, one request at a time. Other Turing GPUs, Windows, concurrent serving and long contexts are unverified. The measured server used about 16.7 GiB of VRAM after warm-up. An 11 GiB RTX 2080 Ti cannot hold this configuration entirely on its GPU.

## What changed on this machine

| 16 fixed tasks, low reasoning, temperature 0 | Reference | SM75 default |
|---|---:|---:|
| Median decode throughput per request | 103.6 tok/s | **230.2 tok/s** |
| Total prompt processing | 25.92 s | 26.92 s |
| Total generation | 25.74 s | 11.44 s |
| Total client wall time | 51.82 s | **38.44 s** |
| Strict passes | 15/16 | 15/16 |
| Maximum observed server VRAM after a request | 16,988 MiB | 17,066 MiB |

The reference is the llama-server shipped in Ollama 0.40.25-rc0 (22089e2be), run separately with the same weights, DFlash2 chain, template, 8K context and Q8 KV. The **2.22× median decode** gain includes the runtime, kernels, draft tree and batch settings. Wall time fell **25.8%**. With the port and batch size held fixed at 512, switching from a chain to a 16-node tree reduced total time from 43.61 to 42.63 seconds.

All 16 final answers and parsed calls matched, including the same SQL error. A separate 188-task check found no additional failed automatic checks in the port. Some outputs differed, including generated code. Each configuration was measured once. These small workloads cannot establish equivalence or predict throughput on another machine. [Per-task results and limitations](benchmarks/README.md)

## Build

Tested on Ubuntu 26.04, Ryzen 5 5600, 32 GB RAM, driver 580.196.07, CUDA Toolkit 12.4, GCC/G++ 12 and CMake 4.2. The build needs Bash, Git, CMake, a CUDA-compatible C++ compiler, nvcc with sm_75 support, curl and GNU coreutils. Builds use native CPU instructions. Compile on the intended host.

Review [Meta's model card, license and usage policy](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF) before downloading. The installer fetches pinned source revisions, builds the server and tests, then downloads and verifies the 15.69 GB target and 1.88 GB draft model. Allow at least 22 GB of free storage. No root privileges or Ollama installation are required.

```bash
git clone https://github.com/munggae-dev/glimmer-turbo-sm75.git
cd glimmer-turbo-sm75
./install.sh
./run.sh
```

The server listens on **127.0.0.1:18279** with the web UI disabled. Stop it with Ctrl+C. There is no API key by default. Keep it on loopback.

In a second terminal, try a request.

```bash
curl -sS http://127.0.0.1:18279/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"muse-glimmer-1.5-30b","messages":[{"role":"user","content":"Explain cache locality in two sentences."}],"reasoning_effort":"low","max_tokens":512}'
```

### Existing weights and compiler overrides

- Put the exact GGUF files named in [versions.env](versions.env) under `models/`, or use the same `MODELS=/path/to/ggufs` for installation and launch. Set `OFFLINE=1` to disable missing model downloads. Initial source checkout still uses GitHub.
- To reuse matching Ollama blobs, run `BLOBS=/path/to/blobs OFFLINE=1 ./install.sh`. This creates verified symlinks. Keep the original blobs while using them.
- Use `CC=gcc-12 CXX=g++-12 NVCC=/path/to/nvcc JOBS=3 ./install.sh` to select compilers or reduce build parallelism. The defaults are gcc-12, g++-12, nvcc and six jobs.
- `./install.sh --prepare-only` fetches and patches source. `--build-only` also compiles. `--models-only` fetches or verifies weights. The scripts preserve existing files on checksum failures. Use a fresh checkout when changing patch versions.
- Optional vision support needs Meta's matching 1.66 GB projector. Run `VISION=1 ./models.sh` and then `VISION=1 ./run.sh`. Only synthetic images have been checked.

### Runtime knobs

| Variable | Default | Purpose |
|---|---|---|
| MODE | tree | Use chain for linear DFlash2 verification |
| NODES | 16 | Maximum verification nodes including the root. Options are 8, 16, 24 and 32 |
| BATCH | 1536 | Logical and physical batch. Use 512 to reduce scratch space. Vision defaults to 512 |
| GLIMMER_PREFILL_MIN | 65 | Restore Q4_K for wide batches. Defaults to 128 for batch 512 or 1024. Set 0 to disable |
| BITS | 12 | Activation precision in packed matmuls. Also accepts 16 |
| CTX / PORT | 8192 / 18279 | Context size and loopback port |

## Verify

Stop the server before the GPU tests. `REAL=0` skips the memory-intensive real-model comparison. The full validation uses three drafter contexts and checks for at least 20,500 MiB free.

```bash
./tests/validate.sh
python3 tests/smoke.py
python3 tests/check_results.py
```

The smoke test checks multi-turn recall, full layer offload, packed weights and actual branching. The last command checks the published measurement tables without a GPU. See [benchmark instructions](benchmarks/README.md) to run the workloads yourself.

## Credits and license

This repository distributes a small additional patch and local tooling. [NevermindNilas/glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo/tree/37769c21b5dd7a5bb2115a127153a37ac525bb2d) provides the packing format, fused kernels and draft tree algorithm. [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp/tree/e922afc6eaafefa3aafe1ef5a806643171b46841) provides the engine and server. The SM75 port and evaluation were developed with OpenAI Codex.

[MIT license](LICENSE) · [glimmer-turbo notice](LICENSE.upstream) · [llama.cpp notice](LICENSE.llama.cpp). Model weights are excluded and governed by Meta's terms. This independent project is unaffiliated with the upstream projects, Meta and NVIDIA.
