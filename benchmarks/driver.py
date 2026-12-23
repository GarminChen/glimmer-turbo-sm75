"""Replay the TITAN RTX workloads against one loopback llama-server."""

import argparse
import hashlib
import json
import os
import runpy
import statistics
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE / "quality"))
import cardscore
import chain
import code_extra
import coding
import more
import score
import suite
from performance import timing
from tasks import tasks

CLIENT = requests.Session()
CLIENT.trust_env = False
URL = "http://127.0.0.1:" + str(int(os.getenv("PORT", "18279")))


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def ask(msg, limit=2048, tools=None, schema=None, temp=0, seed=42):
    body = dict(
        model="muse-glimmer-1.5-30b",
        messages=msg,
        cache_prompt=False,
        stream=False,
        reasoning_effort="low",
        max_tokens=limit,
        temperature=temp,
        seed=seed,
        top_k=64,
        top_p=0.95,
        min_p=0,
    )
    if tools:
        body["tools"] = tools
    if schema:
        body["response_format"] = dict(
            type="json_schema", json_schema=dict(name="result", strict=True, schema=schema)
        )
    start = time.monotonic()
    r = CLIENT.post(URL + "/v1/chat/completions", json=body, timeout=(5, 150))
    if not r.ok:
        raise ValueError(r.text[:300])
    d = r.json()
    c = d["choices"][0]
    m = c["message"]
    tt = d["timings"]
    calls = []
    for call in m.get("tool_calls") or []:
        f = call["function"]
        args = f["arguments"]
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                pass
        calls.append(dict(name=f["name"], arguments=args))
    return dict(
        answer=m.get("content") or "",
        calls=calls,
        reason="stop" if c["finish_reason"] == "tool_calls" else c["finish_reason"],
        think_chars=len(m.get("reasoning_content") or ""),
        tokens=tt["predicted_n"],
        prompt=tt["prompt_n"],
        timing=tt,
        wall=time.monotonic() - start,
        sha=digest(body),
        limit=limit,
    )


def chain_query(messages, tools):
    clean = []
    for m in messages:
        if m["role"] == "tool":
            m = dict(m, tool_call_id=clean[-1]["tool_calls"][0]["id"])
        if m["role"] == "assistant":
            m = dict(
                m,
                tool_calls=[
                    dict(
                        call,
                        function=dict(
                            call["function"],
                            arguments=json.dumps(call["function"]["arguments"], ensure_ascii=False),
                        ),
                    )
                    for call in m.get("tool_calls", [])
                ],
            )
        clean.append(m)
    row = ask(clean, 1024, tools)
    seq.append(row)
    result = dict(
        role="assistant",
        content=row["answer"],
        tool_calls=[dict(id=f"local{i}", type="function", function=f) for i, f in enumerate(row["calls"])],
    )
    return dict(message=result, done_reason=row["reason"], eval_count=row["tokens"])


seq = []


def load(name):
    return json.loads((HERE / "quality" / name).read_text())


KEY = {q["id"]: q["key"] for file in ("test.json", "hard.json") for q in load(file)}
CARD = {q["id"]: q["expected"] for q in more.cards["cases"]}
SAMPLE = {n: k for n, p, k in more.data}


def grade(n, r, check_js=False):
    if n in KEY:
        return r["reason"] == "stop" and unicodedata.normalize("NFC", r["answer"]).strip() == KEY[n]
    if n.startswith("S"):
        try:
            return r["reason"] == "stop" and digest(json.loads(r["answer"])) == digest(
                SAMPLE[n.split("-")[0]]
            )
        except ValueError:
            return False
    if n in CARD:
        fmt, pred = cardscore.parse_output(r["answer"])
        r["fields"] = cardscore.score(CARD[n], pred, fmt)
        return r["fields"]["full"]
    if n.startswith("code_"):
        if not check_js:
            return None
        count, err, plain = coding.grade_code(r)
        extra, _, _ = coding.grade_code(r, code_extra.extended)
        r.update(tests=count, extra_tests=extra, first_error=err)
        return count == 30 and plain
    if n == "receipt_free":
        return score.grade(dict(r, name="data_receipt"))[0]
    if n in suite.cases:
        return score.grade(r)[0]
    if n.startswith("chain_"):
        return r["ok"]
    return None


def perf_tasks():
    for n in list(suite.cases)[:16]:
        c = suite.cases[n]
        yield n, "suite", dict(content=c["prompt"], tools=c.get("tools"))
    prompts = runpy.run_path(str(ROOT / "upstream/bench/bench.py"))["PROMPTS"]
    for i, (n, p) in enumerate(prompts.items()):
        if isinstance(p, str):
            yield n, "public", dict(content=p, limit=256, temp=1, seed=123 + i)
    for i, p in enumerate(json.loads((HERE / "performance/chat.json").read_text())):
        yield "chat" + str(i), "chat", dict(content=p, seed=104, limit=4096)


def jobs(name):
    if name == "perf":
        return list(perf_tasks())
    return list(tasks(["writing", "hard", "extra", "chain", "test"] if name == "text" else [name]))


def evaluate(n, g, kw, js):
    if g in ("suite", "public", "chat"):
        r = timing.ask(CLIENT, URL, n, **kw)
    elif g == "chain":
        seq.clear()
        r = chain.evaluate(kw, chain_query)
        r.update(
            steps=seq.copy(), tokens=sum(t["tokens"] for t in seq), reason=seq[-1]["reason"], sha=digest(kw)
        )
    else:
        r = ask(**kw)
    r.update(name=n, group=g)
    r["strict"] = grade(n, r, js)
    return r


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        group = r["group"]
        if group in ("test", "extra"):
            group = r["name"][0] if group == "test" else r["name"].split("_")[0]
        groups[group].append(r)
    for group, data in groups.items():
        marks = [r["strict"] for r in data if r["strict"] is not None]
        mark = f"{sum(marks)}/{len(marks)}" if marks else "unscored"
        print(group, mark, "wall=%.2fs" % sum(r["wall"] for r in data))
        if group in ("suite", "public", "chat"):
            total = sum(r["tokens"] for r in data)
            seconds = sum(r["timing"]["predicted_ms"] for r in data) / 1000
            print(
                "  median=%.2f pooled=%.2f tok/s"
                % (statistics.median(r["tps"] for r in data), total / seconds)
            )
        if group == "C" and len(data) == 80:
            d = {r["name"]: r["strict"] for r in data}
            print("  both orders", sum(d[n] and d[n[:-1] + "b"] for n in d if n.endswith("a")), "/40")
        if group == "code" and marks:
            print(
                "  JS tests", sum(r["tests"] for r in data), "additional", sum(r["extra_tests"] for r in data)
            )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite", choices=["perf", "text", "sample", "vision"])
    p.add_argument("out", type=Path, help="New JSONL file for final answers, scores and timings")
    p.add_argument("--limit", type=int, help="Run a prefix for smoke testing")
    p.add_argument(
        "--check-js",
        action="store_true",
        help="Execute generated JavaScript in QuickJS. Run in an isolated environment.",
    )
    a = p.parse_args()
    if a.check_js:
        __import__("quickjs")
    todo = jobs(a.suite)
    if a.limit is not None:
        if a.limit < 1:
            p.error("limit must be positive")
        todo = todo[: a.limit]
    if a.out.exists():
        p.error("output already exists")
    warm = ask([dict(role="user", content="Reply 42 only.")], limit=160)
    if warm["answer"].strip() != "42" or not warm["timing"].get("draft_n"):
        raise RuntimeError("check server response and drafter")
    a.out.parent.mkdir(exist_ok=True, parents=True)
    results = []
    with a.out.open("x") as f:
        for i, (n, g, kw) in enumerate(todo, 1):
            r = evaluate(n, g, kw, a.check_js)
            print(json.dumps(r, ensure_ascii=False), file=f, flush=True)
            results.append(r)
            print(f"{i}/{len(todo)}", n, r["reason"], round(r["wall"], 3), flush=True)
    summarize(results)


if __name__ == "__main__":
    main()
