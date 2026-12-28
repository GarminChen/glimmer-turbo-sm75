"""Exercise prefix reuse and mid-document edits on a single local text slot."""

import argparse
import hashlib
import json
import os
import random
import time
from urllib.request import ProxyHandler, Request, build_opener


def client(port):
    opener = build_opener(ProxyHandler({}))

    def call(path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = Request(f"http://127.0.0.1:{port}/{path}", data, {"Content-Type": "application/json"})
        with opener.open(request, timeout=600) as response:
            return json.load(response)

    return call


def messages(text):
    return [{"role": "user", "content": text}]


def token_ids(call, text):
    rendered = call("apply-template", {"messages": messages(text), "reasoning_effort": "low"})
    body = {"content": rendered["prompt"], "parse_special": True, "add_special": True}
    return call("tokenize", body)["tokens"]


def archive(call, length):
    rng = random.Random(915)
    records = [f"QA {i:05d} build {rng.randrange(100000, 999999)} OK\n" for i in range(length // 8)]
    header = "Read this archive. Track only RELEASE_PIN_ALPHA, RELEASE_PIN_BETA and RELEASE_PIN_GAMMA.\n"
    footer = (
        "Return the current ALPHA, BETA and GAMMA release pins in order followed by the request number. "
        "Use digits separated by single spaces. No explanation. Request number = {request}"
    )
    count = int(len(records) * (length - 512) / len(token_ids(call, "".join(records))))
    lines = records[:count]
    for pos, key in zip((0.02, 0.51, 0.95), ("ALPHA", "BETA", "GAMMA")):
        lines[int(pos * count)] = f"RELEASE_PIN_{key} = {{{key}}}\n"

    def render(beta, gamma, request, padding=0):
        template = header + "".join(lines) + " log" * padding + "\n" + footer
        return template.format(ALPHA=811376, BETA=beta, GAMMA=gamma, request=request)

    cases = [
        ("initial", 738462, 954036, 721),
        ("tail", 738462, 954036, 492),
        ("late", 738462, 378056, 301),
        ("middle", 621295, 378056, 654),
    ]
    padding = length - len(token_ids(call, render(*cases[0][1:], padding=1))) + 1
    if padding < 0:
        raise ValueError("Template too large for this fixture")
    for name, beta, gamma, request in cases:
        yield name, render(beta, gamma, request, padding), f"811376 {beta} {gamma} {request}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--length", type=int, choices=(32768, 131072), default=32768)
    parser.add_argument("--allow-recompute", action="store_true", help="Allow the older checkpoint policy")
    args = parser.parse_args()
    call = client(int(os.getenv("PORT", "18279")))
    props = call("props")
    if props["total_slots"] != 1 or props["default_generation_settings"]["n_ctx"] < args.length + 384:
        raise ValueError("Start a fresh single-slot server with CTX=262144")
    previous = []
    for name, text, expected in archive(call, args.length):
        ids = token_ids(call, text)
        if len(ids) != args.length:
            raise ValueError(f"{name} has {len(ids)} input tokens")
        prefix = next((i for i, (x, y) in enumerate(zip(previous, ids)) if x != y), len(previous))
        body = dict(
            model="muse-glimmer-1.5-30b", messages=messages(text), temperature=0,
            reasoning_effort="low", seed=42, max_tokens=384, cache_prompt=True, stream=False,
        )
        start = time.monotonic()
        result = call("v1/chat/completions", body)
        seconds = time.monotonic() - start
        choice = result["choices"][0]
        timing = result["timings"]
        reused = timing["cache_n"]
        correct = choice["finish_reason"] == "stop" and choice["message"]["content"].split() == expected.split()
        print(json.dumps(dict(case=name, sha256=hashlib.sha256(text.encode()).hexdigest(), input=len(ids),
                              prefix=prefix, reused=reused, processed=timing["prompt_n"],
                              seconds=round(seconds, 4), correct=correct)), flush=True)
        if not correct or reused + timing["prompt_n"] != len(ids) or not 0 <= reused <= prefix:
            raise RuntimeError(f"Incorrect answer or cache accounting for {name}")
        if previous and not args.allow_recompute and reused < len(ids) // 4:
            raise RuntimeError(f"Missing checkpoint reuse for {name}")
        previous = ids


if __name__ == "__main__":
    main()
