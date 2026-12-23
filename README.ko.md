# glimmer-turbo-sm75

[English](README.md) · [벤치마크](benchmarks/README.md) · [CUDA 구현](docs/architecture.md) · [변경 이력](CHANGELOG.md)

**NVIDIA TITAN RTX 한 장에서 Muse Glimmer 1.5 30B INT4와 DFlash2를 실행**하는 Linux용 프로젝트입니다. [glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo)를 Turing 아키텍처의 SM 7.5에 맞춰 이식했습니다. OpenAI 호환 API를 제공합니다.

**v0.1.0은 실험 버전입니다.** TITAN RTX 24 GiB, 문맥 8,192토큰, 단일 슬롯에서 검증했습니다. 다른 Turing GPU, Windows, 긴 문맥과 다중 사용자 동시 처리는 검증하지 않았습니다. 예열 후 서버가 약 16.7 GiB의 VRAM을 사용해 11 GiB RTX 2080 Ti로는 이 구성 전체를 GPU에 올릴 수 없습니다.

## 실측

| 16개 고정 과제 · low · 온도 0 | 기존 실행기 | SM75 기본값 |
|---|---:|---:|
| 요청별 생성 속도 중앙값 | 103.6 tok/s | **230.2 tok/s** |
| 입력 처리 합계 | 25.92초 | 26.92초 |
| 생성 시간 합계 | 25.74초 | 11.44초 |
| 요청 완료 시간 합계 | 51.82초 | **38.44초** |
| 엄격 정답 | 15/16 | 15/16 |
| 요청 직후 서버 VRAM 관측 최댓값 | 16,988 MiB | 17,066 MiB |

비교 기준은 Ollama 0.40.25-rc0에 포함된 llama-server(22089e2be)를 별도로 실행한 결과입니다. 본체와 초안 가중치, 템플릿, 8K 문맥, Q8 KV는 동일합니다. **생성 속도 중앙값 2.22배**는 실행기·커널·트리·배치 변경을 모두 반영한 수치입니다. 전체 시간은 **25.8% 감소**했습니다. 이식판에서 배치를 512로 고정하고 단일 경로에서 16노드 트리로 바꿨을 때는 전체 시간이 43.61초에서 42.63초로 줄었습니다.

16개 과제의 최종 응답과 도구 호출은 오답 한 건을 포함해 모두 일치했습니다. 별도 188개 과제에서도 자동 채점 기준으로 기존만 맞힌 사례는 없었습니다. 자유 작문과 코드에서는 다른 답변도 나왔습니다. 각각 한 번씩 측정한 결과입니다. [문항별 기록과 제한 사항](benchmarks/README.md)을 함께 확인하세요.

## 설치

Ubuntu 26.04, Ryzen 5 5600, RAM 32 GB, NVIDIA 드라이버 580.196.07, CUDA Toolkit 12.4, GCC/G++ 12, CMake 4.2에서 검증했습니다. Bash, Git, CMake, 호환 C++ 컴파일러, sm_75를 지원하는 nvcc, curl과 GNU coreutils가 필요합니다. CPU에 맞춰 컴파일하므로 사용할 컴퓨터에서 빌드하세요.

먼저 [Meta 모델 카드와 사용 조건](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF)을 확인하세요. 설치기는 고정 버전의 소스를 받아 빌드한 뒤 본체 15.69 GB와 초안 1.88 GB를 내려받아 SHA-256을 확인합니다. 여유 공간은 22 GB 이상을 권장합니다. 루트 권한과 Ollama 설치는 필요 없습니다.

```bash
git clone https://github.com/munggae-dev/glimmer-turbo-sm75.git
cd glimmer-turbo-sm75
./install.sh
./run.sh
```

서버는 127.0.0.1의 18279 포트에서 실행됩니다. 기본 설정에 API 키가 없으므로 로컬 연결을 유지하세요. 웹 UI는 꺼져 있으며 Ctrl+C로 종료합니다. 별도 터미널에서 다음과 같이 요청할 수 있습니다.

```bash
curl -sS http://127.0.0.1:18279/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"muse-glimmer-1.5-30b","messages":[{"role":"user","content":"캐시 적중률이 무엇인지 두 문장으로 설명해 줘."}],"reasoning_effort":"low","max_tokens":512}'
```

### 설치 옵션

- 이미 받은 모델은 [versions.env](versions.env)에 명시한 파일명으로 models/에 놓거나 설치와 실행 때 모두 `MODELS=/path/to/ggufs`를 지정하세요. `OFFLINE=1`은 모델 추가 다운로드를 막습니다. 최초 소스 설치에는 GitHub 연결이 필요합니다.
- 일치하는 Ollama 파일은 `BLOBS=/path/to/blobs OFFLINE=1 ./install.sh`로 재사용할 수 있습니다. 원본을 검증하고 심볼릭 링크로 연결하므로 사용 중에는 원본 파일을 보존하세요.
- 컴파일러와 병렬 작업 수는 `CC=gcc-12 CXX=g++-12 NVCC=/path/to/nvcc JOBS=3 ./install.sh`처럼 지정합니다. 기본 작업 수는 6입니다.
- `./install.sh --prepare-only`는 소스 준비와 패치 적용, `--build-only`는 컴파일까지, `--models-only`는 모델 확인 및 다운로드만 수행합니다. 버전 변경 시 새 디렉터리에서 시작하세요.
- 비전은 1.66 GB 프로젝터가 필요합니다. `VISION=1 ./models.sh` 후 `VISION=1 ./run.sh`로 실행하세요. 합성 이미지에서만 시험했습니다.

### 실행 설정

| 환경 변수 | 기본값 | 설명 |
|---|---|---|
| MODE | tree | chain으로 단일 경로 검증 가능 |
| NODES | 16 | 루트 포함 최대 노드 수. 8, 16, 24, 32 중 선택 |
| BATCH | 1536 | 논리·물리 배치. 비전 기본값은 512 |
| GLIMMER_PREFILL_MIN | 65 | Q4_K 복원 기준 행 수. 배치 512와 1024에서는 128, 0으로 비활성화 |
| BITS | 12 | 압축 행렬 연산의 활성값 정밀도. 16도 지원 |
| CTX / PORT | 8192 / 18279 | 문맥 크기와 로컬 포트 |

## 검증

GPU 검증 전 서버를 종료하세요. 실모델 검증은 초안 컨텍스트 세 개를 사용하므로 VRAM 여유가 20,500 MiB 이상인지 확인합니다. `REAL=0 ./tests/validate.sh`로 실모델 비교만 생략할 수 있습니다.

```bash
./tests/validate.sh
python3 tests/smoke.py
python3 tests/check_results.py
```

두 번째 명령은 기본 서버를 띄워 연속 대화, GPU 배치, 압축 가중치, 트리 분기를 확인한 뒤 종료합니다. 마지막 명령은 GPU 없이 공개 표를 재검산합니다. [벤치마크 실행법](benchmarks/README.md)도 참고하세요.

## 출처와 라이선스

압축 형식과 트리 검증은 [glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo/tree/37769c21b5dd7a5bb2115a127153a37ac525bb2d), 추론 엔진과 서버는 [llama.cpp](https://github.com/ggml-org/llama.cpp/tree/e922afc6eaafefa3aafe1ef5a806643171b46841)에 기반합니다. 이식과 검증에는 OpenAI Codex를 사용했습니다.

[MIT 라이선스](LICENSE) · [glimmer-turbo 원본 고지](LICENSE.upstream) · [llama.cpp 원본 고지](LICENSE.llama.cpp). 모델 가중치는 배포하지 않으며 Meta의 사용 조건이 적용됩니다. 이 프로젝트는 원작자, Meta, NVIDIA와 독립적으로 진행합니다.
