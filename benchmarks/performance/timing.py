import hashlib
import json
import time


def ask(client, url, name, content, limit=1024, temp=0, seed=42, tools=None):
    body = dict(
        model="muse-glimmer-1.5-30b",
        messages=[dict(role="user", content=content)],
        max_tokens=limit,
        temperature=temp,
        top_k=64,
        top_p=0.95,
        min_p=0,
        seed=seed,
        cache_prompt=False,
        reasoning_effort="low",
        stream=True,
        stream_options={"include_usage": True},
    )
    if tools:
        body["tools"] = tools
    start = time.monotonic()
    first = visible = None
    answer = ""
    thinking = 0
    calls = {}
    timing = {}
    usage = {}
    reason = None
    with client.post(url + "/v1/chat/completions", json=body, timeout=(6, 200), stream=True) as r:
        if not r.ok:
            raise RuntimeError(r.text[:700])
        for line in r.iter_lines(chunk_size=256):
            if line == b"data: [DONE]":
                break
            if not line.startswith(b"data: "):
                continue
            e = json.loads(line[6:])
            if "error" in e:
                raise RuntimeError(str(e["error"])[:600])
            timing = e.get("timings") or timing
            usage = e.get("usage") or usage
            for c in e.get("choices", []):
                reason = c.get("finish_reason") or reason
                delta = c.get("delta", {})
                answer += delta.get("content") or ""
                thinking += len(delta.get("reasoning_content") or delta.get("reasoning") or "")
                for call in delta.get("tool_calls") or []:
                    out = calls.setdefault(call.get("index", 0), dict(name="", arguments=""))
                    for k in out:
                        out[k] += call.get("function", {}).get(k) or ""
                if first is None and (answer or thinking or calls):
                    first = time.monotonic() - start
                if visible is None and (answer.strip() or calls):
                    visible = time.monotonic() - start
    wall = time.monotonic() - start
    for fn in calls.values():
        try:
            fn["arguments"] = json.loads(fn["arguments"])
        except ValueError:
            pass
    if not reason or not timing:
        raise RuntimeError("missing completion or timing")
    result = dict(
        name=name,
        reason="stop" if reason == "tool_calls" else reason,
        answer=answer,
        calls=list(calls.values()),
        thinking_chars=thinking,
        first=first,
        visible=visible,
        wall=wall,
        usage=usage,
        timing=timing,
        tokens=timing["predicted_n"],
        prompt=timing["prompt_n"],
        tps=timing["predicted_per_second"],
        max_tokens=limit,
        temp=temp,
        seed=seed,
        request_sha256=hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(),
    )
    return result
