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
                    dict(model="muse-glimmer-1.5-30b", messages=history, max_tokens=512),
                    120,
                )
                choice = response["choices"][0]
                if choice["finish_reason"] != "stop":
                    raise RuntimeError("Incomplete generation")
                answer = choice["message"]["content"]
                history.append({"role": "assistant", "content": answer})
                print(answer)
            if answer.strip() != "RIVER-823":
                raise RuntimeError("Unexpected answer")
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    output = Path(log.name).read_text(errors="replace")
    for marker in ("offloaded 53/53 layers to GPU", "offloaded 6/6 layers to GPU", "glimmer_q4u packed="):
        if marker not in output:
            raise RuntimeError("Missing " + marker)
    forks = sum(map(int, re.findall(r"glimmer_verify .*?branched=(\d+)", output)))
    if not forks:
        raise RuntimeError("No branching steps observed")
    print("PASS. Branching steps", forks)


if __name__ == "__main__":
    main()
