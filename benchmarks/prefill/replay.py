"""Measure prefill on a running single-slot Glimmer Turbo server on loopback."""

import argparse
import csv
import json
import random
import sys
from pathlib import Path

from prepare import verify

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import driver


def fixed_prompt(target):
    """Match the timed synthetic inputs with the server's actual template and tokenizer."""

    def size(text):
        rendered = driver.CLIENT.post(
            driver.URL + "/apply-template",
            json={"messages": [{"role": "user", "content": text}], "reasoning_effort": "low"},
            timeout=15,
        )
        rendered.raise_for_status()
        tokens = driver.CLIENT.post(
            driver.URL + "/tokenize",
            json={"content": rendered.json()["prompt"], "add_special": True, "parse_special": True},
            timeout=15,
        )
        tokens.raise_for_status()
        return len(tokens.json()["tokens"])

    suffix = "\n마지막 레코드 코드 47291만 답하라."
    head = "기록 목록\n"
    text = head + "".join(f"ID-{x:04d} OK {x * 127 % 99991:05d}\n" for x in range(max(0, target // 10 - 35)))
    if size(text + suffix) > target:
        text = head
    text += " log" * (target - size(text + suffix))
    delta = target - size(text + suffix)
    if delta < 0:
        text = text[: 4 * delta]
    elif delta > 0:
        text += " log" * delta
    return text + suffix


def retrieval(target):
    rng = random.Random(51221)
    pool = [
        f"B{i:05d} v{rng.randrange(1, 9)} {rng.choice(['OK', 'OK', 'VOID'])} {rng.randrange(10000, 99999):05d}"
        for i in range(40000)
    ]
    n = 600
    for _ in range(5):
        rows = pool[:n]
        for frac, key, val in zip((0.03, 0.50, 0.97), ("A043", "C965", "D374"), ("97816", "53248", "16795")):
            rows[int(n * frac)] = key + " v8 OK " + val
        prompt = (
            "다음 로그에서 지정한 세 레코드의 코드를 찾아라. 각 행은 ID, 버전, 상태, 코드 순이다.\n"
            + "\n".join(rows)
            + "\nA043, C965, D374 순서로 세 코드만 공백으로 구분해 출력. 설명 금지."
        )
        r = driver.CLIENT.post(
            driver.URL + "/tokenize", json={"content": prompt, "add_special": False}, timeout=120
        )
        r.raise_for_status()
        tokens = len(r.json()["tokens"])
        if abs(tokens - target) <= 100:
            return prompt
        n = min(len(pool), round(n * target / tokens))
    raise ValueError("Could not reproduce the retrieval input length")


def lengths():
    with (HERE / "lengths.csv").open() as f:
        for row in csv.DictReader(f):
            name = row["test"]
            if name == "long_0":
                kw = {"content": driver.suite.cases[name]["prompt"]}
                answer = str(driver.suite.cases[name]["expected"])
            elif name.startswith("pp"):
                kw = {"content": fixed_prompt(int(name[2:])), "limit": 256}
                answer = "47291"
            else:
                kw = {"content": retrieval(int(name[5:])), "limit": 512}
                answer = "97816 53248 16795"
            result = driver.timing.ask(driver.CLIENT, driver.URL, name, **kw)
            if (
                result["prompt"] != int(row["input_tokens"])
                or result["request_sha256"] != row["request_sha256"]
            ):
                raise ValueError(f"Prompt mismatch for {name}. Check the pinned build, template and date.")
            result["strict"] = result["reason"] == "stop" and result["answer"].split() == answer.split()
            yield result


def suite(directory, check_js):
    data = (directory / "blind.json").read_bytes()
    verify("blind.json", data)
    with (HERE / "titan-rtx.csv").open() as f:
        hashes = {r["case"]: r["scenario_sha256"] for r in csv.DictReader(f)}

    def cases():
        for name in list(driver.suite.cases)[:16]:
            case = driver.suite.cases[name]
            yield (
                name,
                "work",
                {
                    "msg": [{"role": "user", "content": case["prompt"]}],
                    "tools": case.get("tools"),
                    "limit": 1024,
                },
            )
        for case in json.loads(data):
            yield (
                case["id"],
                case["group"],
                {"msg": [{"role": "user", "content": case["prompt"]}], "limit": case["limit"]},
            )
        yield from driver.tasks(["test", "hard", "extra", "chain"])

    keys = {case["id"]: case["answer"] for case in json.loads(data)}
    for name, group, kwargs in cases():
        result = driver.evaluate(name, group, kwargs, check_js)
        if result["sha"] != hashes.pop(name):
            raise ValueError("Scenario digest mismatch for " + name)
        if name in keys:
            result["strict"] = result["reason"] == "stop" and result["answer"].strip() == keys[name]
        yield result
    if hashes:
        raise ValueError("Missing scenarios")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workload", choices=("lengths", "suite"))
    parser.add_argument("output", type=Path, help="New JSONL output path")
    parser.add_argument("--data", type=Path, default=Path("results/data"))
    parser.add_argument(
        "--check-js",
        action="store_true",
        help="Run generated functions in QuickJS. Use an isolated environment.",
    )
    parser.add_argument("--limit", type=int, help="Smoke test only the first N cases")
    a = parser.parse_args()
    if a.limit is not None and a.limit < 1:
        parser.error("--limit must be positive")
    if a.output.exists():
        parser.error("Output already exists")
    if a.check_js:
        __import__("quickjs")
    props = driver.CLIENT.get(driver.URL + "/props", timeout=10)
    props.raise_for_status()
    if props.json()["total_slots"] != 1 or props.json()["default_generation_settings"]["n_ctx"] != 262144:
        parser.error("Start the server with CTX=262144 CHAT_DATE=2026-12-24 ./run.sh")
    warm = driver.ask([{"role": "user", "content": "Reply with 42 only."}], limit=256)
    if not warm["timing"].get("draft_n"):
        raise RuntimeError("DFlash2 inactive")
    jobs = lengths() if a.workload == "lengths" else suite(a.data, a.check_js)
    tokens = passed = scored = count = 0
    ms = wall = 0.0
    a.output.parent.mkdir(exist_ok=True, parents=True)
    with a.output.open("x") as f:
        for count, r in enumerate(jobs, 1):
            timings = [s["timing"] for s in r.get("steps", [r])]
            if any(t["cache_n"] for t in timings):
                raise RuntimeError("Unexpected prompt reuse")
            n = sum(t["prompt_n"] for t in timings)
            elapsed = sum(t["prompt_ms"] for t in timings)
            tokens += n
            ms += elapsed
            wall += r["wall"]
            scored += r["strict"] is not None
            passed += bool(r["strict"])
            print(json.dumps(r, ensure_ascii=False), file=f, flush=True)
            print(count, r["name"], n, round(1000 * n / elapsed, 1), "tok/s", r["strict"], flush=True)
            if a.limit == count:
                break
    print(
        f"{tokens} prompt tokens, {ms / 1000:.3f} s, {tokens * 1000 / ms:.2f} tok/s, {wall:.2f} s wall, {passed}/{scored} passed, {count - scored} ungraded"
    )


if __name__ == "__main__":
    main()
