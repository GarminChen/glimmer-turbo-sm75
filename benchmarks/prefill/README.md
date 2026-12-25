# SM75 prompt processing

On one 24 GiB TITAN RTX, v0.2.0 cut prompt processing time from 144.03 to 51.40 seconds across 231 requests. Generation took about one second longer in total. Client time fell by 25.5%.

## Paired text workloads

| Metric | Previous SM75 path | Tiled prefill, 8-bit |
|---|---:|---:|
| Prompt tokens | 83,080 | 83,080 |
| Prompt time | 144.032 s | 51.397 s |
| Pooled prompt tokens/s | 576.82 | 1,616.44 |
| Timed decode tokens | 41,829 | 41,328 |
| Decode time | 213.138 s | 214.401 s |
| Pooled decode tokens/s | 196.25 | 192.76 |
| Client wall time | 358.010 s | 266.605 s |
| Strict passes | 213/226 | 215/226 |
| Korean reading and short answers | 114/120 | 116/120 |
| External test cases | 66/72 | 66/72 |
| JavaScript tasks | 5/5 | 5/5 |
| Tool calls, routing and simulated workflows | 13/13 | 13/13 |
| Document retrieval | 4/4 | 4/4 |
| Data, schema and SQL tasks | 11/12 | 11/12 |

**Changes in scored answers.** Four cases became correct (`K11`, `K17`, `K21`, `philosophy_11038`). Two regressed (`K16`, `history_4862`). Both runs passed all 150 basic and 500 additional checks on the five generated JavaScript functions. The two runs agreed on final content, parsed calls and finish reasons for 218 tasks, including some shared errors.

**Scope.** We used the previous SM75 engine on December 24 and the new kernels and server on December 25, 2026. The build used the revisions pinned in [versions.env](../../versions.env). Each pass used a single warmed server on Linux with DFlash2 (16 nodes, 15 draft tokens), INT4 target and draft weights, a 262,144-token context, batch and microbatch 1,536, Q8_0 KV, low effort, temperature 0, seed 42 and the same template date. Each client request disabled prompt caching. Every recorded cache count was zero. Measurements exclude startup and warm-up. The speedup includes changes to both checkpoint policy and matrix operations.

**Counting.** The 226 tasks include three multi-turn tool workflows, resulting in 231 calls. The longest request in the paired workloads had 3,334 input tokens. One workflow (`chain_track`) produced different intermediate text, changing two subsequent requests. Excluding that workflow gives 573.27 versus 1,612.07 prompt tokens/s. The 40 reading questions each appear in two answer orders. Four structured data prompts also appear in a schema-constrained version. One run per profile on a sample used during development cannot establish a general quality improvement. GPU temperature, run order and output lengths can affect the times.

The [paired CSV](titan-rtx.csv) contains one row per task. Divide total input tokens by total input seconds for pooled prefill. For decode, subtract one token per request from the output count before dividing by total decode seconds. The last prompt batch already produces that first token. The scenario hash covers the original request JSON or the starting tool scenario. `same_inputs` additionally checks all request hashes and prompt lengths in order. Rerun `python3 tests/check_results.py` to verify totals offline.

## Separate length probes

| Actual prompt tokens | Trials | Prompt tokens/s | Prompt time |
|---:|---:|---:|---:|
| 256 | 1 | 1,818.5 | 0.141 s |
| 512 | 3 | 1,950.7 | 0.262 s |
| 1,024 | 3 | 1,928.4 | 0.531 s |
| 1,536 | 3 | 1,875.8 | 0.819 s |
| 3,334 | 1 | 1,725.2 | 1.933 s |
| 8,185 | 1 | 1,674.2 | 4.889 s |
| 16,358 | 1 | 1,518.2 | 10.775 s |
| 32,676 | 1 | 1,391.8 | 23.477 s |

The [streamed measurements](lengths.csv) use the new 8-bit prefill mode. Repeated lengths show medians. The first four sizes use synthetic fixed-length prompts. The next size uses the existing `long_0` task. The three largest prompts test recovery of codes inserted at 3%, 50% and 97% of a synthetic log. All three codes were returned in order on each request. Full-window retrieval at 262,144 tokens remains untested in this release. The length probes ran separately from the 226-task comparison.

## Replay

Run from the project root after installation. Start the server in one terminal. Use one GPU slot and ensure enough free VRAM for the larger context. The default server context for ordinary use remains 8,192 tokens.

```bash
CHAT_DATE=2026-12-24 CTX=262144 GLIMMER_PREFILL_MODE=8 ./run.sh
```

In another terminal, create a Python environment. The length probes only need the standard benchmark dependencies.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r benchmarks/requirements.txt
python benchmarks/prefill/replay.py lengths results/lengths-8.jsonl
```

The full suite combines the 16 fixed tasks, 72 external cases and 138 automatically checked tasks. The optional preparation command fetches the test splits of [GSM8K](https://github.com/openai/grade-school-math), [BIG-Bench Hard](https://github.com/suzgunmirac/BIG-Bench-Hard) and [MMLU-Pro](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro). Review their terms before downloading. The repository includes [selection IDs and SHA-256 digests](manifest.json). The datasets stay in your local results directory. To use already downloaded files, put them in `results/data` and omit `--download`.

```bash
python -m pip install duckdb==1.5.6
python benchmarks/prefill/prepare.py results/data --download
python benchmarks/prefill/replay.py suite results/suite-8.jsonl
```

The last command leaves the five JavaScript tasks ungraded by default. For the full score, install `benchmarks/requirements-js.txt` and add `--check-js` to that command. This executes generated code in QuickJS with time and memory limits. Use an isolated environment without sensitive data. The optional grader and the public data preparation were tested on Python 3.12.

For a quick check use `--limit 1`. Choose a new output path on each run. The scripts target loopback, use the port in `PORT` or 18279, and check the digests for the selected workload. To compare profiles, stop the server and repeat with `GLIMMER_PREFILL_MODE=legacy`, `mixed` or `12`. The legacy option restores the previous prefill and checkpoint policy. See the [v0.1.0 release](https://github.com/munggae-dev/glimmer-turbo-sm75/releases/tag/v0.1.0) for the exact older source.
