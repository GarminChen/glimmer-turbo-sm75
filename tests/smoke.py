"""Start a fresh local server, check two turns and real tree forks, then stop."""

import json
import os
import re
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

root = Path(__file__).resolve().parents[1]
port = int(os.getenv("PORT", "18279"))
opener = build_opener(ProxyHandler({}))


def api(path, body=None, timeout=5):
    data = json.dumps(body).encode() if body else None
    req = Request(f"http://127.0.0.1:{port}" + path, data, {"Content-Type": "application/json"})
    with opener.open(req, timeout=timeout) as response:
        return json.load(response)


def main():
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))
    (root / "logs").mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=root / "logs", prefix="smoke-", suffix=".log", delete=False) as log:
        print("Server log", log.name, flush=True)
        env = dict(os.environ, MODE="tree", VISION="0", CHAT_DATE="2026-12-23")
        proc = subprocess.Popen(["./run.sh"], cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 300
            while proc.poll() is None and time.monotonic() < deadline:
                try:
                    if api("/health").get("status") == "ok":
                        break
                except (URLError, TimeoutError):
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError("Server did not become ready")
            history = []
            for text in (
                "이번 대화의 확인 코드는 RIVER-823야. 알았으면 OK만 출력해.",
                "처음에 알려 준 확인 코드만 적어 줘.",
            ):
                history.append({"role": "user", "content": text})
                response = api(
                    "/v1/chat/completions",
                    {
                        "model": "muse-glimmer-1.5-30b",
                        "messages": history,
                        "max_tokens": 512,
                        "cache_prompt": True,
                    },
                    120,
                )
                choice = response["choices"][0]
                if choice["finish_reason"] != "stop":
                    raise RuntimeError("Incomplete generation")
                if len(history) > 1 and response["timings"]["cache_n"] <= 0:
                    raise RuntimeError("Follow-up did not reuse any prompt tokens")
                answer = choice["message"]["content"]
                history.append({"role": "assistant", "content": answer})
                print(answer)
            print("Follow-up cached tokens", response["timings"]["cache_n"])
            if answer.strip() != "RIVER-823":
                raise RuntimeError("Unexpected answer")
            prompt = "Read these records.\n" + "".join(f"row {i} OK {33 * i}\n" for i in range(100))
            prompt += "The last key is TULIP-176. Return only that key."
            fresh = api(
                "/v1/chat/completions",
                {
                    "model": "muse-glimmer-1.5-30b",
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": 512,
                    "cache_prompt": False,
                    "temperature": 0,
                    "seed": 42,
                    "reasoning_effort": "low",
                },
                120,
            )
            t = fresh["timings"]
            if t["cache_n"] != 0 or t["prompt_n"] < 512 or t["prompt_ms"] <= 0:
                raise RuntimeError("Expected a fresh wide prompt")
            if fresh["choices"][0]["message"]["content"].strip() != "TULIP-176":
                raise RuntimeError("Fresh prompt recall failed")
            print("Uncached prefill", t["prompt_n"], "tokens", round(t["prompt_per_second"], 1), "tok/s")

        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    output = Path(log.name).read_text(errors="replace")
    mode = env.get("GLIMMER_PREFILL_MODE", "8")
    if env.get("GLIMMER_PREFILL_MIN") == "0":
        mode = "legacy"
    w8 = env.get("W8") or ("0" if mode == "legacy" else "1")
    enabled = "0" if mode == "legacy" or w8 == "0" else "1"
    tiles = env.get("GLIMMER_KV_TILE") or enabled
    periodic = env.get("GLIMMER_SWA_PERIODIC") or enabled
    for marker in (
        f" W8={w8} ",
        f"SM75 kv_tile={tiles} swa_periodic={periodic}",
        f"SM75 prefill_mode={mode} ",
        "offloaded 53/53 layers to GPU",
        "offloaded 6/6 layers to GPU",
        "glimmer_q4u packed=",
    ):
        if marker not in output:
            raise RuntimeError("Missing " + marker)
    forks = sum(map(int, re.findall(r"glimmer_verify .*?branched=(\d+)", output)))
    if not forks:
        raise RuntimeError("No branching steps observed")
    print("PASS. Branching steps", forks)


if __name__ == "__main__":
    main()
