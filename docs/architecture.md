# Turing port notes

The build starts with llama.cpp `e922afc6`, applies the three patches from glimmer-turbo `37769c2` in order and then applies [sm75.patch](../patches/sm75.patch). The original DFlash2 tree builder, sampling rules and model template are preserved. GPU code is compiled for SM75 with CUDA Toolkit 12.4. The port has no custom driver or system-level dependency on Ollama.

## Matrix operations

The port decomposes larger warp operations into instructions supported by Turing. Fragment and accumulator order matter, especially when both signs of the packed activations are present. See the [PTX matrix instruction reference](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#warp-level-matrix-instructions-mma).

| Operation | Original tile | Turing implementation |
|---|---|---|
| Packed INT4 weights | m16n8k64 | Four m8n8k32 operations, signed or mixed signed/unsigned |
| INT8 attention scores | m16n8k32 | Four m8n8k16 operations |
| Half precision attention | m16n8k16 | Two m16n8k8 operations, preserving FP16 or FP32 accumulation |

The two optimized attention paths use aligned 16-byte synchronous copies on SM75 and the existing block barriers. The BF16-specialized projection is excluded on this GPU. GGML handles those operations through its normal CUDA implementation. The x86 pause intrinsic uses a narrower header to keep nvcc 12.4 from parsing unrelated AVX-512 declarations.

## Prefill and decoding

The upstream loader checks that all sub-block scales and offsets allow packing. Eligible Q4_K blocks go from 144 bytes to 133 bytes in Q4_U layout, while the original GGUF files remain unchanged. The target and draft together used 113,533,056 packed blocks, saving about 1,191 MiB in weight buffers. Other buffers affect total VRAM.

On the first port, 16 fixed requests took 84.18 seconds, including 72.49 seconds of prompt processing. The packed matmul was expensive at large batch sizes. The SM75 prefill path reconstructs the Q4_K integer and scale fields of one matrix in GPU scratch space for wide operations. It then calls the normal GGML CUDA matmul. Narrow operations, including tree verification, retain the packed layout. Reconstructing the same weight bytes does not guarantee identical logits because activation handling and accumulation can differ.

The default uses a 1,536-row batch and switches at 65 rows. Set `BATCH=512 GLIMMER_PREFILL_MIN=128` to limit scratch space. `GLIMMER_PREFILL_MIN=0` disables reconstruction.

## Runtime evidence

The server records three useful signals. No token contents are needed to count branches.

- `glimmer_q4u` reports packed tensors, blocks and bytes saved.
- `glimmer_verify` reports verification steps, tree batches, total nodes including roots, steps with sibling nodes, and accepted paths using a non-first child. An alternative edge is not a count of extra tokens saved.
- The CUDA loader reports 53/53 target layers and 6/6 draft layers on the GPU. Some auxiliary buffers remain on the host.

## Validation scope

The [INT4 test](../tests/test-int4.cu) compares 9,552 outputs from nine shapes at 12- and 16-bit activation precisions with CPU integer dot products. It uses inputs with unit scale. It also checks exact Q4_K byte reconstruction for 1,248 and 3,744 synthetic blocks at inner dimensions 6,656 and 19,968, including all 64 offsets.

The upstream test programs compare small attention kernels, random model tree verification, a 10,000-trial sampling experiment on a tiny model and a short run with real weights. The original real-model run found zero top-token differences at 138 accepted and 120 random path positions across 16 rounds. This checks a single prompt. Numerical errors, peak memory, large contexts and sampling quality require separate interpretation. See the [benchmark notes](../benchmarks/README.md).
